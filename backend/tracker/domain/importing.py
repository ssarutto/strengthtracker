"""Pure domain logic ported from StrengthTracker 3; no web-framework imports."""
from __future__ import annotations
import hashlib, io, json, logging, math, re, unicodedata, zipfile
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Optional
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd
from scipy.optimize import brentq, minimize
from scipy.special import logsumexp, ndtr
from .model import *

COLUMN_ALIASES = {
    "date": ["performedat", "datetime", "workoutdatetime", "date", "workoutdate", "sessiondate", "trainingdate"],
    "time": ["time", "sessiontime", "workouttime", "starttime"],
    "lift": ["lift", "liftname", "exercise", "exercisename", "movement"],
    "weight": ["weight", "weightlbs", "weightlb", "weightkg", "load", "loadkg", "loadlbs", "workingweight"],
    "reps": ["reps", "repetitions", "repsperset", "repetition", "rep"],
    "rir": ["rir", "repsinreserve", "repetitionsinreserve"],
    "rpe": ["rpe", "ratingofperceivedexertion"],
    "sets": ["sets", "numberofsets", "setcount", "worksets", "numsets"],
    "set_number": ["setnumber", "setno", "setindex", "set"],
    "session": ["sessiontag", "sessionlabel", "sessionid", "session", "workoutid"],
    "notes": ["notes", "note", "comments", "comment"],
    "unit": ["unit", "units", "weightunit", "loadunit"],
    "set_type": ["settype", "type", "kind"],
    "include": ["includeinestimate", "include", "useforestimation", "useinmodel"],
    "scheme": ["setsreps", "setsxreps", "scheme", "repscheme"],
}

def normalized_header(value):
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", str(value)).lower())

def infer_columns(columns):
    result = {}
    for field_name, aliases in COLUMN_ALIASES.items():
        matches = [(aliases.index(normalized_header(c)), str(c)) for c in columns if normalized_header(c) in aliases]
        if matches:
            result[field_name] = min(matches)[1]
    return result

def wide_columns(columns):
    groups = {}
    for c in columns:
        name = normalized_header(c)
        name = re.sub(r"(?:lbs?|kgs?)$", "", name)
        match = re.fullmatch(r"(?:set)?(\d+)(weight|load|reps|rir|rpe)", name)
        reverse = re.fullmatch(r"(?:set)?(weight|load|reps|rir|rpe)(\d+)", name)
        if match or reverse:
            number, field_name = (match[1], match[2]) if match else (reverse[2], reverse[1])
            field_name = "weight" if field_name == "load" else field_name
            groups.setdefault(int(number), {})[field_name] = str(c)
    return dict(sorted(groups.items()))

def detect_header(frame):
    best = (0, 0)
    for i in range(min(len(frame), 30)):
        row = frame.iloc[i].tolist()
        mapping = infer_columns(row)
        score = sum(k in mapping for k in ["date", "lift", "weight", "reps"]) * 4 + len(mapping) + 2 * bool(wide_columns(row))
        if score > best[0]:
            best = (score, i)
    return best[1]

def upload_sheets(content: bytes, filename: str):
    if len(content) > 50 * 1024 * 1024:
        raise ValueError("upload at most 50 mb at a time")
    suffix = filename.lower().rsplit(".", 1)[-1]
    if suffix == "csv":
        return ["csv"]
    if suffix not in {"xlsx", "xlsm", "xls"}:
        raise ValueError("choose an .xlsx, .xlsm, .xls or .csv file")
    if suffix in {"xlsx", "xlsm"}:
        import zipfile
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            if sum(info.file_size for info in archive.infolist()) > 512 * 1024 * 1024:
                raise ValueError("the expanded workbook is too large; split it into smaller files")
    with pd.ExcelFile(io.BytesIO(content), engine="xlrd" if suffix == "xls" else "openpyxl") as book:
        return list(book.sheet_names)

def read_sheet(content: bytes, filename: str, sheet: str, header_row: Optional[int] = None, last_row: int = 0):
    suffix = filename.lower().rsplit(".", 1)[-1]
    if suffix == "csv":
        try:
            raw = pd.read_csv(io.BytesIO(content), header=None, dtype=object, sep=None, engine="python", encoding="utf-8-sig", nrows=MAX_IMPORT_ROWS + 32)
        except UnicodeDecodeError:
            raise ValueError("save the csv as utf-8, or upload the excel workbook directly") from None
        epoch = "1899-12-30"
    else:
        with pd.ExcelFile(io.BytesIO(content), engine="xlrd" if suffix == "xls" else "openpyxl") as book:
            raw = pd.read_excel(book, sheet_name=sheet, header=None, dtype=object, nrows=MAX_IMPORT_ROWS + 32)
            epoch = str(getattr(book.book, "epoch", "1904-01-01" if getattr(book.book, "datemode", 0) else "1899-12-30"))
    header_row = detect_header(raw) if header_row is None else int(header_row)
    if not 0 <= header_row < len(raw):
        raise ValueError("header row is outside the sheet")
    end = min(last_row, len(raw)) if last_row else len(raw)
    frame = raw.iloc[header_row + 1:end].copy()
    if len(frame) > MAX_IMPORT_ROWS:
        raise ValueError(f"split sheets larger than {MAX_IMPORT_ROWS:,} data rows")
    headers = [str(x).strip() if not pd.isna(x) else f"unnamed_{i+1}" for i, x in enumerate(raw.iloc[header_row])]
    if len(set(headers)) != len(headers):
        raise ValueError("some column headings are identical; give each column a distinct heading")
    frame.columns = headers
    frame.attrs.update(header_row=header_row, excel_epoch=epoch, sheet=sheet)
    return frame

def missing(value):
    return value is None or (isinstance(value, str) and not value.strip()) or (not isinstance(value, str) and pd.isna(value))

def spreadsheet_number(value, label, decimal_comma=False):
    if not isinstance(value, str):
        return float(value)
    s = value.strip().replace("\u00a0", "")
    s = re.sub(r"\s*(?:lbs?|pounds?|kgs?|kilograms?)\s*$", "", s, flags=re.I)
    if decimal_comma:
        if "," in s:
            s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        if not re.fullmatch(r"[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?", s):
            raise ValueError(f"ambiguous comma in {label}; choose the decimal-comma option")
        s = s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        raise ValueError(f"unrecognized {label}: {value}") from None

def spreadsheet_date(value, tz, date_order, epoch):
    if isinstance(value, str) and date_order == "unambiguous":
        m = re.match(r"^(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})(?:\s|$)", value.strip())
        if m and int(m[1]) <= 12 and int(m[2]) <= 12 and int(m[1]) != int(m[2]):
            raise ValueError("ambiguous date; select month/day or day/month explicitly")
    if isinstance(value, (float, int, np.integer, np.floating)):
        value = pd.Timestamp(epoch) + pd.Timedelta(days=float(value))
    return stamp(value, tz, dayfirst=date_order == "day/month")

@dataclass
class ImportPlan:
    workouts: list[Workout] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    source_rows: int = 0

    def preview(self):
        return pd.DataFrame([{"date/time (utc)": w.when, "lift": w.lift, "session": w.session_tag,
                              "sets": len(w.sets), "eligible sets": sum(s.estimated_1rm() is not None for s in w.sets),
                              "set details (lb × reps @ rir)": "; ".join(f"{s.weight:g} × {s.reps} @ {s.rir if s.rir is not None else '?'}" for s in w.sets),
                              "notes": w.notes} for w in self.workouts])

def parse_sheet(frame: pd.DataFrame, mapping: dict, unit="lb", tz="UTC", date_order="unambiguous", fill_context=False,
                decimal_comma=False, wide=False, default_rir=None, lift_aliases=None) -> ImportPlan:
    plan = ImportPlan()
    wide_map = wide_columns(frame.columns) if wide else {}
    for field_name in ("date", "lift"):
        if not mapping.get(field_name):
            plan.errors.append({"sheet": frame.attrs.get("sheet", "sheet"), "row": 0, "error": f"map the {field_name} column"})
    if not wide and (not mapping.get("weight") or not (mapping.get("reps") or mapping.get("scheme"))):
        plan.errors.append({"sheet": frame.attrs.get("sheet", "sheet"), "row": 0, "error": "map weight and reps (or a sets × reps column)"})
    if wide and not wide_map:
        plan.errors.append({"sheet": frame.attrs.get("sheet", "sheet"), "row": 0, "error": "no set 1 weight/reps style columns were found"})
    if plan.errors:
        return plan
    groups, carry = {}, {}
    expanded = 0
    for index, row in frame.iterrows():
        if all(missing(x) for x in row):
            carry.clear()
            continue
        plan.source_rows += 1
        row_number = int(index) + 1
        try:
            values = {k: row[c] for k, c in mapping.items() if c and c in frame.columns}
            for field_name in ("date", "lift", "session"):
                if missing(values.get(field_name)):
                    if fill_context and field_name in carry:
                        values[field_name] = carry[field_name]
                else:
                    carry[field_name] = values[field_name]
            t = spreadsheet_date(values.get("date"), tz, date_order, frame.attrs.get("excel_epoch", "1899-12-30"))
            if not missing(values.get("time")):
                raw_time = values["time"]
                local_day = str(t.tz_convert(tz).date())
                if isinstance(raw_time, (float, int, np.integer, np.floating)):
                    fraction = finite_number(raw_time, "Excel time fraction", 0, 1)
                    if fraction == 1:
                        raise ValueError("Excel time must be below one day")
                    clock = (pd.Timestamp("2000-01-01") + pd.Timedelta(seconds=round(fraction * 86400))).time()
                else:
                    clock = raw_time.timetz() if isinstance(raw_time, (datetime, pd.Timestamp)) else raw_time
                t = stamp(local_day + " " + str(clock), tz)
            lift = clean_name(values.get("lift"))
            lift = (lift_aliases or {}).get(lift.casefold(), lift)
            tag_value = values.get("session", "daily")
            tag = "daily" if missing(tag_value) else str(int(tag_value)) if isinstance(tag_value, (int, float)) and float(tag_value).is_integer() else str(tag_value).strip()
            groups_key = (t.isoformat(), lift.casefold(), tag)
            sets_for_row = []
            specs = [(n, values | {k: row[c] for k, c in cols.items()}) for n, cols in wide_map.items()] if wide else [(None, values)]
            for ordinal, data in specs:
                if wide and all(missing(data.get(k)) for k in ["weight", "reps"]):
                    continue
                count = 1 if missing(data.get("sets")) or wide else spreadsheet_number(data["sets"], "sets", decimal_comma)
                rep_value = data.get("reps")
                scheme = data.get("scheme") if not missing(data.get("scheme")) else rep_value
                match = re.fullmatch(r"\s*(\d+)\s*[x×]\s*(\d+)\s*", str(scheme)) if not missing(scheme) else None
                if match:
                    if not missing(data.get("sets")) and count != int(match[1]):
                        raise ValueError("sets column disagrees with the sets × reps expression")
                    count, rep_value = int(match[1]), int(match[2])
                count = finite_number(count, "sets", 1, 1000, True)
                reps = finite_number(spreadsheet_number(rep_value, "reps", decimal_comma), "reps", 1, 100, True)
                raw_weight = data.get("weight")
                weight = spreadsheet_number(raw_weight, "weight", decimal_comma)
                weight_header = wide_map[ordinal].get("weight", "") if wide else mapping.get("weight", "")
                header_unit = re.search(r"(lbs?|kgs?|pounds?|kilograms?)$", normalized_header(weight_header))
                inferred_unit = header_unit[1] if header_unit else unit
                selected_unit = data.get("unit", inferred_unit)
                if missing(selected_unit):
                    selected_unit = inferred_unit
                suffix = re.search(r"(lbs?|pounds?|kgs?|kilograms?)\s*$", str(raw_weight).strip(), flags=re.I)
                if suffix:
                    selected_unit = suffix[1]
                selected_unit = str(selected_unit).lower().strip()
                if selected_unit in {"kg", "kgs", "kilogram", "kilograms"}:
                    weight *= LB_PER_KG
                elif selected_unit not in {"lb", "lbs", "pound", "pounds"}:
                    raise ValueError("weight unit must be lb or kg")
                q = None if missing(data.get("rir")) else spreadsheet_number(data["rir"], "rir", decimal_comma)
                if not missing(data.get("rpe")):
                    rpe = finite_number(spreadsheet_number(data["rpe"], "rpe", decimal_comma), "rpe", 0, 10)
                    if q is not None and abs(q - (10 - rpe)) > 0.05:
                        raise ValueError("rir and rpe disagree (rir must equal 10 − rpe)")
                    q = 10 - rpe
                if q is None:
                    q = default_rir
                kind = "work" if missing(data.get("set_type")) else str(data["set_type"]).strip().lower()
                if kind in {"warm-up", "warm up", "w"}:
                    kind = "warmup"
                use = truth(data.get("include"), True)
                position = ordinal if wide else None if missing(data.get("set_number")) else finite_number(spreadsheet_number(data["set_number"], "set number", decimal_comma), "set number", 1, MAX_IMPORT_SETS, True)
                for repeat in range(count):
                    s = WorkoutSet(weight, reps, q, 1, kind, use).validate()
                    sets_for_row.append((position + repeat if position is not None else None, row_number, repeat, s))
                expanded += count
                if expanded > MAX_IMPORT_SETS:
                    raise ValueError(f"split imports larger than {MAX_IMPORT_SETS:,} expanded sets")
            if not sets_for_row:
                raise ValueError("this row has no sets")
            if groups_key not in groups:
                groups[groups_key] = {"workout": Workout(t.isoformat(), lift, [], session_tag=tag, source="import", local_date=str(t.tz_convert(tz).date())), "rows": [], "notes": []}
            group = groups[groups_key]
            group["rows"].extend(sets_for_row)
            if not missing(values.get("notes")) and str(values["notes"]) not in group["notes"]:
                group["notes"].append(str(values["notes"]))
        except (ValueError, TypeError, OverflowError, KeyError) as exc:
            plan.errors.append({"sheet": frame.attrs.get("sheet", "sheet"), "row": row_number, "error": str(exc)})
    for group in groups.values():
        positions = [x[0] for x in group["rows"] if x[0] is not None]
        if len(positions) != len(set(positions)):
            plan.errors.append({"sheet": frame.attrs.get("sheet", "sheet"), "row": 0, "error": f"duplicate set numbers for {group['workout'].lift} on {group['workout'].local_date}; supply distinct session labels or correct numbering"})
        if positions and len(positions) != len(group["rows"]):
            plan.errors.append({"sheet": frame.attrs.get("sheet", "sheet"), "row": 0, "error": "some sets in a session have numbers and others do not; map a complete numbering column or unmap it"})
        group["rows"].sort(key=lambda x: (x[0] if x[0] is not None else x[1], x[2]))
        w = group["workout"]
        w.sets = [x[3] for x in group["rows"]]
        w.notes = "\n".join(group["notes"])
        try:
            plan.workouts.append(w.validate())
        except ValueError as exc:
            plan.errors.append({"sheet": frame.attrs.get("sheet", "sheet"), "row": 0, "error": str(exc)})
    plan.workouts.sort(key=lambda w: (stamp(w.when), w.lift.casefold(), w.session_tag))
    excluded = sum(s.estimated_1rm() is None for w in plan.workouts for s in w.sets)
    if excluded:
        plan.warnings.append(f"{excluded:,} sets will be logged for workload but excluded from capacity estimation")
    if fill_context:
        plan.warnings.append("blank date/lift/session cells were filled from preceding rows; blank separator rows reset this")
    if not plan.workouts and not plan.errors:
        plan.errors.append({"sheet": frame.attrs.get("sheet", "sheet"), "row": 0, "error": "no workout rows found"})
    return plan


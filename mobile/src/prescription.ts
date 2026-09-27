import type {Prescription} from './types';

export function practicalLoad(prescription: Prescription, unit: 'lb' | 'kg'): number | null {
  if (prescription.weight_lb == null) return null;
  const increment = unit === 'kg' ? 2.5 : 5;
  const inUnit = prescription.weight_lb / (unit === 'kg' ? 2.2046226218487757 : 1);
  const rounded = Math.round(inUnit / increment) * increment;
  return rounded > 0 ? rounded : null;
}

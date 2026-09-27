import {Platform} from 'react-native';
import {File, Paths} from 'expo-file-system';
import * as Sharing from 'expo-sharing';
import {request} from './api';

export async function download(path: string, name: string, mime: string) {
  const response = await request(path);
  const bytes = new Uint8Array(await response.arrayBuffer());
  if (Platform.OS === 'web') {
    const url = URL.createObjectURL(new Blob([bytes], {type: mime}));
    const element = document.createElement('a'); element.href = url; element.download = name; element.click();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  } else {
    const file = new File(Paths.cache, name);
    file.write(bytes);
    if (await Sharing.isAvailableAsync()) await Sharing.shareAsync(file.uri, {mimeType: mime, dialogTitle: 'export strengthtracker data'});
    else throw new Error(`sharing is not available on this device. export from the web client instead.`);
  }
}

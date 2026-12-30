# FishFresh Android app

## Features

- Choose a fish photo and request basic image-quality checks.
- Register a fish batch from the app.
- Generate and display a QR code for the registered batch.
- Scan a QR code or enter a token to retrieve the batch record.
- Build a standalone Android APK; Expo Go is not required.

## Install dependencies

```bash
cd mobile
npm install
```

## Configure the backend address

The app reads `EXPO_PUBLIC_API_URL`. The development fallback is currently:

```text
http://192.168.1.83:8000
```

If your computer's LAN IP changes, create a `.env` file inside `mobile`:

```env
EXPO_PUBLIC_API_URL=http://YOUR_COMPUTER_LAN_IP:8000
```

Start the backend on port 8000 and keep the phone and computer on the same Wi-Fi network. Do not use `localhost` in the phone app; on a phone, that points to the phone itself.

For an APK that works outside your local Wi-Fi, deploy the backend and set `EXPO_PUBLIC_API_URL` to its public HTTPS address before building. Never ship a public APK with a private LAN address.

## Check dependencies

```bash
npx expo-doctor
npx expo install --check
```

Resolve dependency errors before building.

## Build a standalone APK

Install EAS CLI and sign in to your Expo account:

```bash
npm install --global eas-cli
eas login
```

Then build:

```bash
npm run build:apk
```

The `preview` profile in `eas.json` is configured with `android.buildType: apk`. EAS builds in the cloud and provides a build page when complete. Download the APK on Android and install it. Expo Go is not required.

For a Play Store Android App Bundle:

```bash
npm run build:aab
```

## Limitations

The current backend does not contain a trained fish-freshness model. Image checks are not freshness or food-safety tests. QR lookup returns a stored record but cannot independently verify that the physical fish matches it.

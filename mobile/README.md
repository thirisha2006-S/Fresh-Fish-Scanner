# FishFresh Android app

## 1. Install dependencies

Open a terminal in the project folder:

```bash
cd mobile
npm install
```

## 2. Start the backend

Start the FishFresh FastAPI backend on your computer and keep it running on port 8000.

The current mobile app is configured to use:

```text
http://192.168.1.83:8000
```

This address is for local testing only. Your Android phone and computer must be connected to the same Wi-Fi network. If your computer's LAN IP changes, update `API_URL` in `App.tsx` before building again.

For an APK used outside your Wi-Fi network, deploy the backend to a public HTTPS URL and update `API_URL` to that URL. Do not distribute an APK that points to a private LAN address.

## 3. Build a standalone Android APK (no Expo Go)

Install EAS CLI and sign in to your Expo account:

```bash
npm install --global eas-cli
eas login
```

Build the installable APK:

```bash
npm run build:apk
```

The `preview` profile in `eas.json` is configured with `android.buildType: apk`. EAS builds the app in the cloud and provides a link to the APK when the build completes. Download that APK on your Android phone and install it. Expo Go is not required.

## 4. Optional: build an Android App Bundle

For a Play Store release build:

```bash
npm run build:aab
```

This uses the `production` profile and creates an Android App Bundle (AAB), not an installable APK.

## 5. Run in development

For development with Expo Go:

```bash
npx expo start
```

## Current features and limitations

- Select a fish photo from the phone gallery and send it to the backend for image-quality checks.
- Scan a batch QR code and retrieve its traceability record.
- A trained fish-freshness AI model is not configured yet. Image-quality checks are not freshness or food-safety tests.

# FishFresh Android app

## Build a standalone Android APK (Expo Go is not required)

### 1. Prerequisites

- Node.js LTS and npm
- An Expo account
- The FishFresh FastAPI backend running and reachable by the Android phone

### 2. Install the app dependencies

From the repository root:

```bash
cd mobile
npm install
```

### 3. Configure the backend address

The app reads `EXPO_PUBLIC_API_URL`. For local Wi-Fi testing, the fallback in `App.tsx` is currently:

```text
http://192.168.1.83:8000
```

If your computer's LAN IP changes, create a `.env` file inside `mobile` with:

```env
EXPO_PUBLIC_API_URL=http://YOUR_COMPUTER_LAN_IP:8000
```

Keep the backend running on port 8000. The Android phone and computer must be on the same Wi-Fi network. Do not use `localhost` in the phone app; on a phone, that points to the phone itself.

For an APK that works outside your local Wi-Fi, deploy the backend and set `EXPO_PUBLIC_API_URL` to its public HTTPS address before building. The current HTTP/LAN configuration is for development only.

### 4. Build the APK

Install EAS CLI and sign in:

```bash
npm install --global eas-cli
eas login
```

Build the standalone APK:

```bash
npm run build:apk
```

The `preview` profile in `eas.json` sets `android.buildType` to `apk`. EAS builds in the cloud and prints a build page/link when the build is complete. Download the APK to the Android phone and install it. Expo Go is not needed.

### 5. Troubleshooting before building

Run these checks from the `mobile` folder:

```bash
npx expo-doctor
npx expo install --check
```

Resolve reported dependency mismatches before starting the cloud build. If the app cannot connect after installation, verify the backend URL, backend process, Wi-Fi network, and firewall rules on the computer.

## App capabilities and limitations

- Choose a fish photo from the phone gallery and send it to the backend for basic image-quality checks.
- Scan a batch QR code or enter a token to retrieve its traceability record.
- A trained fish-freshness AI model is not configured. Image-quality checks are not freshness or food-safety tests.
- A QR lookup returns a stored record; it does not independently prove that the fish matches the record.

const allowCleartext = process.env.FISHFRESH_ALLOW_CLEARTEXT === "true";

export default ({ config }) => ({
  ...config,
  plugins: [
    ...(config.plugins ?? []),
    [
      "expo-build-properties",
      {
        android: {
          usesCleartextTraffic: allowCleartext,
        },
      },
    ],
  ],
});

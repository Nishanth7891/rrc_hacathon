@echo off
echo ======================================================================
echo 🌾 KISAN VOICE — FREE HTTPS TUNNEL FOR MOBILE DEMO
echo ======================================================================
echo.
echo Mobile browsers (iOS Safari and Android Chrome) require HTTPS to
echo enable the microphone.
echo.
echo Starting secure tunnel for port 3000...
echo.
echo Once the URL appears below (e.g. https://...loca.lt):
echo 1. Open that URL on your phone
echo 2. Click "Click to Continue" (friendly localtunnel safety gate)
echo 3. Add "/call" to open the voice call screen:
echo    https://your-url.loca.lt/call
echo.
echo ======================================================================
echo.

npx --yes localtunnel --port 3000

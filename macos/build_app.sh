#!/bin/zsh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP="$ROOT/QFlash.app"

rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"

cat > "$APP/Contents/Info.plist" << 'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleExecutable</key>
    <string>QFlash</string>
    <key>CFBundleIdentifier</key>
    <string>com.local.qflash.mac</string>
    <key>CFBundleName</key>
    <string>QFlash</string>
    <key>CFBundleDisplayName</key>
    <string>QFlash</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>CFBundleShortVersionString</key>
    <string>1.0</string>
    <key>CFBundleVersion</key>
    <string>1</string>
    <key>LSMinimumSystemVersion</key>
    <string>14.0</string>
    <key>NSHighResolutionCapable</key>
    <true/>
    <key>NSAppTransportSecurity</key>
    <dict>
        <key>NSAllowsLocalNetworking</key>
        <true/>
    </dict>
</dict>
</plist>
EOF

swiftc -O -parse-as-library \
    -target arm64-apple-macosx14.0 \
    -framework SwiftUI -framework AppKit -framework Foundation \
    "$ROOT/macos/QFlashApp.swift" \
    -o "$APP/Contents/MacOS/QFlash"

echo "Built $APP successfully!"
ls -lh "$APP/Contents/MacOS/QFlash"

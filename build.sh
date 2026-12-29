#!/bin/bash
# Build a Universal 2 application using the macOS Command Line Tools.
set -euo pipefail
export PATH=/usr/bin:/bin:/usr/sbin:/sbin

root="$(cd "$(dirname "$0")" && pwd -P)"
output="${1:-$root/build}"
mkdir -p "$output"
output="$(cd "$output" && pwd -P)"
cd "$root"

app="$output/Unify Coding.app"
if [[ -e "$app" || -L "$app" ]]; then
    identifier="$(plutil -extract CFBundleIdentifier raw -o - "$app/Contents/Info.plist" 2>/dev/null || true)"
    if [[ -L "$app" || "$identifier" != app.unifycoding.desktop ]]; then
        echo 'Refusing to replace an unrelated application or symbolic link.' >&2
        exit 1
    fi
fi

# Only these modules are shipped. Keep development files and caches out.
resources=(app/service.py app/compat.py app/standalone.py app/discover.py app/activity.py
           app/gpu.py app/native.py app/pty_session.py LICENSE THIRD-PARTY-NOTICES.txt)
for source in "${resources[@]}" third_party/xterm/{xterm.js,xterm.css,LICENSE}; do
    if [[ ! -s "$source" ]]; then
        printf 'Missing build input %s\n' "$source" >&2
        exit 1
    fi
done

# Stage the complete bundle before replacing any previously verified build.
stage="$(mktemp -d "$output/.unify.XXXXXXXX")"
cleanup() {
    if [[ -e "$stage/previous.app" && ! -e "$app" ]]; then
        mv "$stage/previous.app" "$app" || return 1
    fi
    rm -rf -- "$stage"
}
trap cleanup EXIT
export HOME="$stage/home" TMPDIR="$stage/tmp" XDG_CACHE_HOME="$stage/cache"
export CLANG_MODULE_CACHE_PATH="$stage/clang" SWIFT_MODULECACHE_PATH="$stage/swift"
bundle="$stage/Unify Coding.app"
contents="$bundle/Contents"
assets="$contents/Resources"
executable="$contents/MacOS/UnifyCoding"
icons="$stage/AppIcon.iconset"
mkdir -p "$HOME" "$TMPDIR" "$XDG_CACHE_HOME" "$CLANG_MODULE_CACHE_PATH" \
    "$SWIFT_MODULECACHE_PATH" "$contents/MacOS" "$assets" "$icons"

/usr/bin/python3 -I -B scripts/render.py "$assets"
cp -X "${resources[@]}" "$assets/"
swiftc=(xcrun --sdk macosx swiftc -module-cache-path "$SWIFT_MODULECACHE_PATH"
        -file-prefix-map "$root=.")
"${swiftc[@]}" mac/Icon.swift -o "$stage/icon"
"$stage/icon" "$icons" "$assets/AppIcon.icns"

for arch in arm64 x86_64; do
    "${swiftc[@]}" -O -parse-as-library -module-name UnifyCoding \
        -target "$arch-apple-macosx13.0" mac/App.swift -o "$stage/UnifyCoding-$arch"
done
xcrun lipo -create "$stage/UnifyCoding-arm64" "$stage/UnifyCoding-x86_64" -output "$executable"

cat > "$contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleDevelopmentRegion</key><string>zh-Hans</string>
  <key>CFBundleDisplayName</key><string>Unify Coding</string>
  <key>CFBundleName</key><string>Unify Coding</string>
  <key>CFBundleIdentifier</key><string>app.unifycoding.desktop</string>
  <key>CFBundleExecutable</key><string>UnifyCoding</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleVersion</key><string>110</string>
  <key>CFBundleShortVersionString</key><string>1.1.0</string>
  <key>CFBundleIconFile</key><string>AppIcon.icns</string>
  <key>LSMinimumSystemVersion</key><string>13.0</string>
  <key>LSApplicationCategoryType</key><string>public.app-category.developer-tools</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSAppleEventsUsageDescription</key><string>根据你的操作打开系统终端，使用 OpenSSH 登录所选设备。</string>
  <key>NSAppTransportSecurity</key>
  <dict><key>NSAllowsLocalNetworking</key><true/></dict>
  <key>NSPrincipalClass</key><string>NSApplication</string>
</dict>
</plist>
PLIST

plutil -lint -s "$contents/Info.plist"
codesign --force --sign - --timestamp=none "$bundle"
codesign --verify --strict --all-architectures "$bundle"
architectures="$(xcrun lipo -archs "$executable")"
[[ "$architectures" == 'x86_64 arm64' || "$architectures" == 'arm64 x86_64' ]]
for source in "${resources[@]}"; do
    cmp "$source" "$assets/$(basename "$source")"
done
cmp third_party/xterm/xterm.js "$assets/terminal.js"
cmp third_party/xterm/xterm.css "$assets/terminal.css"

if [[ -e "$app" ]]; then
    mv "$app" "$stage/previous.app"
fi
mv "$bundle" "$app"
printf 'Built and verified Unify Coding 1.1.0 (arm64, x86_64)\n'

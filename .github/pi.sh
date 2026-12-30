#!/bin/bash
# What the Linux loop does with a commit: $1 is where the results go. (Warnings stay warnings: one crate's do not hide the next one's.)
O=$1
if [ -f .github/pi-check ]; then
  # Only whether these commits build, one after the other.
  for c in $(cat .github/pi-check); do git fetch -q --depth 1 origin "$c" && git checkout -q -f "$c" && { sed -i 's/match &self.backend {/match self.backend {/; s/Backend::Metal(m) =>/Backend::Metal(ref m) =>/; s/Backend::Cuda(c) =>/Backend::Cuda(ref c) =>/; s/Backend::DirectX(d) =>/Backend::DirectX(ref d) =>/' crates/bae-aex-runner/src/gpu.rs; cargo check --locked --all-targets -p bae-render -p bae-aex-host -p bae-aex -p bae-aex-runner -p bae-plugin -p bae-ui-motion > "$O/check-$c.txt" 2>&1; echo "$c $?"; grep -E "^error" -A6 "$O/check-$c.txt" | head -40; }; done
  exit 0
fi
UI=; [ -f .github/pi-ui-only ] && UI=1   # (nothing but the panels: src.sh with UI="<tests>" UIONLY=1)
panels() {
  [ "$(cat .github/pi-ui)" = none ] || [ -f .github/pi-linked ] && return 0   # (only the programs for the Mac)
  cargo clippy --locked --no-deps --keep-going -p bae-ui -p bae-ui-motion --all-targets > "$O/clippy.txt" 2>&1; echo "clippy of the panels $?"; grep -E '^(error|warning)' "$O/clippy.txt" | sort | uniq -c | sort -rn | head -40
  grep -vE '^ *(Compiling|Checking|Downloaded|Downloading)' "$O/clippy.txt" | head -2500 > "$O/clippy-ui.txt"; rm -f "$O/clippy.txt"; grep -q '^error' "$O/clippy-ui.txt" && return 1
  [ -f .github/pi-shellwin ] && { cargo-zigbuild clippy --locked --no-deps --target x86_64-pc-windows-gnu -p bae-shell --lib > "$O/clippy-shell-win.txt" 2>&1; echo "clippy of the shell for Windows $?"; grep -E '^(error|warning)' -A9 "$O/clippy-shell-win.txt" | grep -v "generated" | head -80; tail -c 60000 "$O/clippy-shell-win.txt" > "$O/x"; mv "$O/x" "$O/clippy-shell-win.txt"; }
  if [ ! -e /usr/share/vulkan/icd.d/lvp_icd.x86_64.json ] && [ ! -e /usr/share/vulkan/icd.d/lvp_icd.json ]; then sudo apt-get install -yq mesa-vulkan-drivers > /dev/null 2>&1; fi
  cargo test --locked --no-fail-fast -p bae-ui --lib settings > /tmp/a.txt 2>&1; cargo test --locked --no-fail-fast -p bae-ui-motion --lib -- $(cat .github/pi-ui) > /tmp/b.txt 2>&1
  for f in /tmp/a.txt /tmp/b.txt; do grep -E '^test result|FAILED|panicked|^error' $f; grep -vE '\.\.\. ok$|^$|Compiling' $f | tail -200; done > "$O/tests-ui.txt"; grep -E '^test result|FAILED|panicked|^error' "$O/tests-ui.txt" | sort -u
}
# The examiner on its own, for macOS and Windows (needs nothing of either system's but what zig brings).
W="$RUNNER_TEMP/w"; mkdir -p "$W"
if ! command -v cargo-zigbuild > /dev/null; then pip install -q --break-system-packages ziglang cargo-zigbuild || pip install -q ziglang cargo-zigbuild; rustup target add aarch64-apple-darwin x86_64-pc-windows-gnu; fi
printf '[package]\nname = "examiner"\nversion = "0.0.0"\nedition = "2024"\n[lib]\ncrate-type = ["cdylib"]\npath = "%s"\n[dependencies]\nafter-effects-sys = "=0.4.0"\n[profile.dev]\ndebug = false\nstrip = true\n[workspace]\n' "$PWD/crates/bae-aex-runner/examples/examiner/lib.rs" > "$W/Cargo.toml"
cp rust-toolchain.toml "$W/"
if [ -z "$UI" ] && [ ! -f .github/pi-release ]; then
for t in aarch64-apple-darwin x86_64-pc-windows-gnu; do (cd "$W" && cargo zigbuild --target $t 2>&1 | grep -v Compiling | tail -300) > "$O/build-$t.txt"; tail -1 "$O/build-$t.txt"; done
cp "$W/target/aarch64-apple-darwin/debug/libexaminer.dylib" "$W/target/x86_64-pc-windows-gnu/debug/examiner.dll" "$O/" 2>/dev/null
# (What is there so far, before the long part.)
git -C "$O" init -q -b out 2>/dev/null; (cd "$O" && git config user.name 'github-actions[bot]' && git config user.email '41898282+github-actions[bot]@users.noreply.github.com' && git add -A . && git commit -q -m "examiner" && git -c "http.https://github.com/.extraheader=AUTHORIZATION: basic $(printf 'x-access-token:%s' "$TOKEN" | base64 -w0)" push -q -f "https://github.com/$GITHUB_REPOSITORY" out:refs/heads/tmp/pi-out); rm -rf "$O/.git"
[ -f .github/pi-only-examiner ] && exit 0
# (The runner has no GPU here.)
sed -i 's/match &self.backend {/match self.backend {/; s/Backend::Metal(m) =>/Backend::Metal(ref m) =>/; s/Backend::Cuda(c) =>/Backend::Cuda(ref c) =>/; s/Backend::DirectX(d) =>/Backend::DirectX(ref d) =>/' crates/bae-aex-runner/src/gpu.rs
[ -e crates/bae-aex-runner/src/stay.rs ] && printf '\n#[cfg(not(any(target_os = "macos", windows)))]\nmod app {\n    pub(super) fn begin(_: usize) {}\n    pub(super) fn wake() {}\n    pub(super) fn in_front() -> bool {\n        true\n    }\n    pub(super) fn hand_over() {}\n    pub(super) fn run() {}\n}\n' >> crates/bae-aex-runner/src/stay.rs
[ -e crates/bae-aex-runner/src/stay/program.rs ] && printf '\n#[cfg(not(any(target_os = "macos", windows)))]\nmod system {\n    use super::*;\n    pub(super) fn program(is: &Path) -> Program {\n        Program { text: is.as_os_str().as_encoded_bytes().to_vec() }\n    }\n    pub(super) unsafe fn lead(_: *const c_void) {}\n}\n' >> crates/bae-aex-runner/src/stay/program.rs
for t in aarch64-apple-darwin x86_64-pc-windows-gnu; do
  rustup target add $t > /dev/null 2>&1; cargo-zigbuild clippy --locked --no-deps --keep-going --target $t -p bae-aex-host -p bae-aex-runner --lib --bins > "$O/clippy-$t.txt" 2>&1
  echo "clippy for $t $?"; grep -E '^(error|warning)' "$O/clippy-$t.txt" | sort | uniq -c | sort -rn | head -40; grep -vE '^ *(Compiling|Checking|Downloaded|Downloading)' "$O/clippy-$t.txt" | head -1500 > "$O/x"; mv "$O/x" "$O/clippy-$t.txt"
done
cargo clippy --locked --no-deps --keep-going -p bae-model -p bae-media -p bae-render -p bae-aex-host -p bae-aex -p bae-aex-runner -p bae-ui -p bae-ui-motion --all-targets > "$O/clippy.txt" 2>&1
echo "clippy $?"; grep -E '^(error|warning)' "$O/clippy.txt" | sort | uniq -c | sort -rn | head -60
grep -vE '^ *(Compiling|Checking|Downloaded|Downloading)' "$O/clippy.txt" | head -2500 > "$O/clippy-short.txt"; rm -f "$O/clippy.txt"
# (So far, for who waits.)
git -C "$O" init -q -b out 2>/dev/null; (cd "$O" && git config user.name 'github-actions[bot]' && git config user.email '41898282+github-actions[bot]@users.noreply.github.com' && git add -A . && git commit -q -m clippy && git -c "http.https://github.com/.extraheader=AUTHORIZATION: basic $(printf 'x-access-token:%s' "$TOKEN" | base64 -w0)" push -q -f "https://github.com/$GITHUB_REPOSITORY" out:refs/heads/tmp/pi-clippy-out); rm -rf "$O/.git"
grep -q '^error' "$O/clippy-short.txt" && exit 1
elif [ ! -f .github/pi-release ]; then panels || exit 1
fi
stubs() {
for f in apps/bae/src/shell/mac_panels.m apps/bae/src/file_association.m; do python3 - "$f" <<'P'
import re,sys
s=open(sys.argv[1]).read(); out=['#include <stdint.h>','#include <stddef.h>','#include <stdbool.h>']; seen=set()
for m in re.finditer(r'^(?!static|typedef|#|@|//|\s)([A-Za-z_][\w<>* ]*?[\s*]+)(bae_\w+)\s*\(([^)]*)\)\s*\{',s,re.M|re.S):
    if m[2] not in seen: seen.add(m[2]); out.append((f'void {m[2]}(void) {{}}' if m[1].strip()=='void' else f'long {m[2]}(void) {{ return 0; }}'))
open(sys.argv[1],'w').write('\n'.join(out)+'\n'); print(sys.argv[1],sorted(seen))
P
done
  }
if [ -f .github/pi-quick ]; then
  stubs
  # Only whether it is right as far as this machine can tell: the shell for Windows and the Mac, and the tests of what changed.
  for t in x86_64-pc-windows-gnu aarch64-apple-darwin; do cargo-zigbuild clippy --locked --no-deps --keep-going --target $t -p bae-shell --lib > "$O/shell-$t.txt" 2>&1; echo "clippy of the shell for $t $?"; grep -E '^(error|warning)' -A12 "$O/shell-$t.txt" | grep -v generated | head -60; tail -c 40000 "$O/shell-$t.txt" > "$O/x"; mv "$O/x" "$O/shell-$t.txt"; done
  if [ ! -e /usr/share/vulkan/icd.d/lvp_icd.x86_64.json ] && [ ! -e /usr/share/vulkan/icd.d/lvp_icd.json ]; then sudo apt-get install -yq mesa-vulkan-drivers > /dev/null 2>&1; fi
  grep -q hears .github/pi-quick && cargo build --locked -p bae-aex-runner --bins --examples 2>&1 | tail -1
  while read -r what; do [ -n "$what" ] || continue; echo "== $what"; cargo test --locked --no-fail-fast $what > /tmp/q.txt 2>&1; grep -E '^test result|FAILED|panicked|^error' -A4 /tmp/q.txt | head -60; done < .github/pi-quick
  exit 0
fi
# To be run on a Mac: the test programs, linked against frameworks that are only names (nothing of Apple's).
M=/private/tmp/pi-mac; sudo mkdir -p $M && sudo chown "$(id -u)" $M; F=$M/fw; mkdir -p $F
for one in AGL:A ARKit:A AVFAudio:A AVFoundation:A AVKit:A AVRouting:A Accelerate:A Accessibility:A AccessoryAccess:A Accounts:A ActivityKit:A AdServices:A AdSupport:A AddressBook:A AppIntents:A AppIntentsTypeSupport:A AppKit:C AppTrackingTransparency:A AppleScriptKit:A AppleScriptObjC:A ApplicationServices:A AudioAccessoryKit:A AudioToolbox:A AudioUnit:A AudioVideoBridging:A AuthenticationServices:A AutomaticAssessmentConfiguration:A Automator:A BackgroundAssets:A BackgroundTasks:A BrowserEngineCore:A BrowserEngineKit:A BusinessChat:A CFNetwork:A CLLogEntry:A CalendarStore:A CallKit:A CarKey:A Carbon:A Charts:A Cinematic:A ClassKit:A ClassKitUI:A CloudKit:A Cocoa:A Collaboration:A ColorSync:A Combine:A CompositorServices:A ComputeGraph:A ContactProvider:A Contacts:A ContactsUI:A CoreAI:A CoreAudio:A CoreAudioKit:A CoreAudioTypes:A CoreBluetooth:A CoreData:A CoreDisplay:A CoreFoundation:A CoreGraphics:A CoreHID:A CoreHaptics:A CoreImage:A CoreLocation:A CoreMIDI:A CoreMIDIServer:A CoreML:A CoreMedia:A CoreMediaIO:A CoreMotion:A CoreServices:A CoreSpotlight:A CoreTelephony:A CoreText:A CoreTransferable:A CoreVideo:A CoreWLAN:A CrashReportExtension:A CreateML:A CreateMLComponents:A CryptoKit:A CryptoTokenKit:A DVDPlayback:A DataDetection:A DeclaredAgeRange:A DeveloperToolsSupport:A DeviceActivity:A DeviceCheck:A DeviceDiscoveryExtension:A DirectoryService:A DiscRecording:A DiscRecordingUI:A DiskArbitration:A DiskImageKit:A DockKit:A DriverKit:A EventKit:A ExceptionHandling:A ExecutionPolicy:A ExtensionFoundation:A ExtensionKit:A ExternalAccessory:A FSKit:A FamilyControls:A FileProvider:A FileProviderUI:A FinanceKit:A FinanceKitUI:A FinderSync:A ForceFeedback:A Foundation:C FoundationModels:A GLKit:A GLUT:A GSS:A GameController:A GameKit:A GameSave:A GameplayKit:A GeoToolbox:A GroupActivities:A HealthKit:A Hypervisor:A ICADevices:A IOBluetooth:A IOBluetoothUI:A IOKit:A IOSurface:A IOUSBHost:A IdentityDocumentServices:A IdentityDocumentServicesUI:A IdentityLookup:A ImageCaptureCore:A ImageIO:A ImagePlayground:A ImmersiveMediaSupport:A InputMethodKit:A InstallerPlugins:A InstantMessage:A Intents:A IntentsUI:A JavaNativeFoundation:A JavaRuntimeSupport:A JavaScriptCore:A JavaVM:A Kerberos:A Kernel:A KernelManagement:A LDAP:A LatentSemanticMapping:A LightweightCodeRequirements:A LinkPresentation:A LinkSecurity:A LiveCommunicationKit:A LocalAuthentication:A LocalAuthenticationEmbeddedUI:A MLCompute:A MailKit:A ManagedApp:A ManagedAppDistribution:A ManagedSettings:A MapKit:A Matter:A MatterSupport:A MediaAccessibility:A MediaExtension:A MediaIntelligence:A MediaIntents:A MediaLibrary:A MediaPlayer:A MediaToolbox:A Message:B Metal:A MetalFX:A MetalKit:A MetalPerformancePrimitives:A MetalPerformanceShaders:A MetalPerformanceShadersGraph:A MetricKit:A ModelIO:A MultipeerConnectivity:A MusicKit:A MusicUnderstanding:A NaturalLanguage:A NearbyInteraction:A NetFS:A Network:A NetworkExtension:A NotificationCenter:A NowPlaying:A OSAKit:A OSLog:A OpenAL:A OpenCL:A OpenDirectory:A OpenGL:A PCSC:A PDFKit:A PHASE:A PaperKit:A ParavirtualizedGraphics:A PassKit:A PencilKit:A PermissionKit:A Photos:A PhotosUI:A PreferencePanes:A ProximityReaderStub:A PushKit:A PushToTalk:A QTKit:A Quartz:A QuartzCore:A QuickLook:A QuickLookThumbnailing:A QuickLookUI:A RealityFoundation:A RealityKit:A RelevanceKit:A ReplayKit:A Ruby:2.6 SafariServices:A SafetyKit:A SceneKit:A ScreenCaptureKit:A ScreenSaver:A ScreenTime:A ScriptingBridge:A Security:A SecurityFoundation:A SecurityInterface:A SecurityUI:A SensitiveContentAnalysis:A SensorKit:A ServiceManagement:A SharedWithYou:A SharedWithYouCore:A ShazamKit:A Social:A SoundAnalysis:A SpatialPreview:A Speech:A SpriteKit:A StateReporting:A StickerFoundation:A StickerKit:A StoreKit:A SuggestedActions:A SwiftData:A SwiftUI:A SwiftUICore:A Symbols:A SyncServices:A System:B SystemConfiguration:A SystemExtensions:A TWAIN:A TabularData:A Tcl:8.5 TelephonyMessagingKit:A ThreadNetwork:A TipKit:A Tk:8.5 Translation:A USDKit:A UniformTypeIdentifiers:A UserNotifications:A UserNotificationsUI:A VideoDecodeAcceleration:A VideoSubscriberAccount:A VideoToolbox:A Virtualization:A Vision:A VisionKit:A VisualIntelligence:A WeatherKit:A WebKit:A WiFiAware:A WidgetKit:A WorkoutKit:A _ARKit_SwiftUI:A _AVKit_SwiftUI:A _AppIntents_AppKit:A _AppIntents_HealthKit:A _AppIntents_SwiftUI:A _AuthenticationServices_SwiftUI:A _CompositorServices_SwiftUI:A _Contacts_AppIntents:A _CoreData_CloudKit:A _CoreSpotlight_FoundationModels:A _DeviceActivity_SwiftUI:A _FinanceKit_AppIntents:A _FoundationModels_AppKit:A _FoundationModels_SwiftUI:A _GeoToolbox_AppIntents:A _GroupActivities_AppKit:A _Intents_TipKit:A _LinkPresentation_AppIntents:A _LocalAuthentication_SwiftUI:A _LocationEssentials:A _ManagedAppDistribution_SwiftUI:A _MapKit_SwiftUI:A _MediaIntents_AppIntents:A _MediaPlayer_AppIntents:A _MusicKit_SwiftUI:A _NowPlaying_AppIntents:A _PassKit_SwiftUI:A _PermissionKit_AppKit:A _PermissionKit_SwiftUI:A _PhotosUI_SwiftUI:A _PhotosUI_WidgetKit:A _Photos_AppIntents:A _QuickLook_SwiftUI:A _RealityKit_ComputeGraph:A _RealityKit_SwiftUI:A _SceneKit_SwiftUI:A _ScreenCaptureKit_SwiftUI:A _SharedWithYou_AppIntents:A _SpatialPreview_SwiftUI:A _SpatialPreview_USDKit:A _SpriteKit_SwiftUI:A _StoreKit_SwiftUI:A _SwiftData_CoreData:A _SwiftData_SwiftUI:A _Translation_SwiftUI:A _USDKit_RealityKit:A _UserNotifications_AppIntents:A _Vision_FoundationModels:A _WebKit_SwiftUI:A _WorkoutKit_SwiftUI:A iTunesLibrary:A vecLib:A vmnet:A; do
  n=${one%:*}; mkdir -p $F/$n.framework; printf -- "--- !tapi-tbd\ntbd-version: 4\ntargets: [ arm64-macos, arm64e-macos ]\ninstall-name: '/System/Library/Frameworks/$n.framework/Versions/${one#*:}/$n'\nexports:\n  - targets: [ arm64-macos, arm64e-macos ]\n    symbols: [ _bae_only_a_name_$n ]\n...\n" > $F/$n.framework/$n.tbd
done
printf -- "--- !tapi-tbd\ntbd-version: 4\ntargets: [ arm64-macos, arm64e-macos ]\ninstall-name: '/usr/lib/libobjc.A.dylib'\nexports:\n  - targets: [ arm64-macos, arm64e-macos ]\n    symbols: [ _bae_only_a_name_objc ]\n...\n" > $F/libobjc.tbd
if [ -f .github/pi-release ]; then
  # The released program (without linking everything into one) of this commit and of the one it is compared with, for a Mac.
  stubs() {
for f in apps/bae/src/shell/mac_panels.m apps/bae/src/file_association.m; do python3 - "$f" <<'P'
import re,sys
s=open(sys.argv[1]).read(); out=['#include <stdint.h>','#include <stddef.h>','#include <stdbool.h>']; seen=set()
for m in re.finditer(r'^(?!static|typedef|#|@|//|\s)([A-Za-z_][\w<>* ]*?[\s*]+)(bae_\w+)\s*\(([^)]*)\)\s*\{',s,re.M|re.S):
    if m[2] not in seen: seen.add(m[2]); out.append((f'void {m[2]}(void) {{}}' if m[1].strip()=='void' else f'long {m[2]}(void) {{ return 0; }}'))
open(sys.argv[1],'w').write('\n'.join(out)+'\n'); print(sys.argv[1],sorted(seen))
P
done
  }
  export RUSTFLAGS="-Clink-arg=-F$F -Clink-arg=-L$F -Clink-arg=-undefined -Clink-arg=dynamic_lookup" CARGO_PROFILE_RELEASE_LTO=false CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16 CARGO_PROFILE_RELEASE_DEBUG=0 CARGO_PROFILE_RELEASE_STRIP=symbols CARGO_TARGET_DIR=$M/target
  B=$(cat .github/pi-release); mkdir -p $M/rel
  for one in after before; do
    [ $one = before ] && { git fetch -q --depth 1 origin "$B" && git reset -q --hard "$B"; }
    stubs; timeout 1700 cargo-zigbuild build --release --target aarch64-apple-darwin -p bae -p bae-aex-runner > "$O/release-$one.txt" 2>&1; echo "$one for the Mac: $?"; grep -E "^error" -A12 "$O/release-$one.txt" | head -40
    mkdir -p $M/rel/$one; cp $M/target/aarch64-apple-darwin/release/bae $M/target/aarch64-apple-darwin/release/bae-aex-runner $M/rel/$one/
  done
  (cd $M/rel && tar -czf - after before | split -b 90m - "$O/release.tgz."); ls -la "$O"
  exit 0
fi
export RUSTFLAGS="-Clink-arg=-F$F -Clink-arg=-L$F -Clink-arg=-undefined -Clink-arg=dynamic_lookup"
[ -n "$UI" ] || { for what in "build --bins --examples" "test --no-run --lib --test stays --test idle --test suites$([ -e crates/bae-aex-runner/tests/asleep.rs ] && echo " --test asleep")$([ -e crates/bae-aex-runner/tests/crowd.rs ] && echo " --test crowd")$([ -e crates/bae-aex-runner/tests/hears.rs ] && echo " --test hears")$([ -e crates/bae-aex-runner/tests/sees_layer.rs ] && echo " --test sees_layer")$([ -e crates/bae-aex-runner/tests/give_up.rs ] && echo " --test give_up")$([ -e crates/bae-aex-runner/tests/family.rs ] && echo " --test family")"; do CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_TEST_DEBUG=0 CARGO_TARGET_DIR=$M/target cargo-zigbuild $what --target aarch64-apple-darwin -p bae-aex-runner > "$O/mac-build.txt" 2>&1; echo "for the Mac: $what $?"; grep -vE '^ *(Compiling|Checking|Downloaded|Downloading)' "$O/mac-build.txt" | tail -40 | cut -c1-1500; done ; }
[ -n "$UI" ] || { CARGO_PROFILE_TEST_DEBUG=0 CARGO_TARGET_DIR=$M/target cargo-zigbuild test --no-run --lib --target aarch64-apple-darwin -p bae-aex -p bae-aex-host > "$O/mac-aex.txt" 2>&1; echo "bae-aex's tests for the Mac: $?" ; }
unset RUSTFLAGS; D=$M/target/aarch64-apple-darwin/debug
[ -n "$UI" ] || { if [ -e $D/bae-aex-runner ]; then (cd $M && tar -cz $(ls target/aarch64-apple-darwin/debug/bae-aex-runner target/aarch64-apple-darwin/debug/examples/*.dylib) $(find target/aarch64-apple-darwin/debug -type f -perm -u+x \( -name 'stays-*' -o -name 'idle-*' -o -name 'suites-*' -o -name 'asleep-*' -o -name 'crowd-*' -o -name 'hears-*' -o -name 'sees_layer-*' -o -name 'give_up-*' -o -name 'family-*' -o -name 'bae_aex_runner-*' -o -name 'bae_aex-*' -o -name 'bae_aex_host-*' \) | grep -vE '\.(d|rlib|rmeta|o|dylib)$') | split -b 90m - "$O/mac.tgz."); ls -la "$O"/mac.tgz.*; fi ; }
# The whole program for the Mac, as far as it goes. (Two files of the shell need Apple's headers: they do nothing here.)
for f in apps/bae/src/shell/mac_panels.m apps/bae/src/file_association.m; do python3 - "$f" <<'P'
import re,sys
s=open(sys.argv[1]).read(); out=['#include <stdint.h>','#include <stddef.h>','#include <stdbool.h>']; seen=set()
for m in re.finditer(r'^(?!static|typedef|#|@|//|\s)([A-Za-z_][\w<>* ]*?[\s*]+)(bae_\w+)\s*\(([^)]*)\)\s*\{',s,re.M|re.S):
    if m[2] not in seen: seen.add(m[2]); out.append((f'void {m[2]}(void) {{}}' if m[1].strip()=='void' else f'long {m[2]}(void) {{ return 0; }}'))
open(sys.argv[1],'w').write('\n'.join(out)+'\n'); print(sys.argv[1],sorted(seen))
P
done
export RUSTFLAGS="-Clink-arg=-F$F -Clink-arg=-L$F -Clink-arg=-undefined -Clink-arg=dynamic_lookup"
CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_STRIP=symbols CARGO_TARGET_DIR=$M/target timeout 900 cargo-zigbuild build --keep-going --target aarch64-apple-darwin -p bae > "$O/mac-bae.txt" 2>&1; echo "BAE for the Mac: $?"; grep -E "^error" -A14 "$O/mac-bae.txt" | cut -c1-400 | head -80
CARGO_PROFILE_TEST_DEBUG=0 CARGO_PROFILE_TEST_STRIP=symbols CARGO_TARGET_DIR=$M/target timeout 900 cargo-zigbuild test --no-run --lib --target aarch64-apple-darwin -p bae-shell > "$O/mac-shell.txt" 2>&1; echo "the shell's tests for the Mac: $?"; grep -E "^error" -A14 "$O/mac-shell.txt" | cut -c1-400 | head -60
[ -f .github/pi-ui ] && [ "$(cat .github/pi-ui)" != none ] && { CARGO_PROFILE_TEST_DEBUG=0 CARGO_PROFILE_TEST_STRIP=symbols CARGO_TARGET_DIR=$M/target timeout 900 cargo-zigbuild test --no-run --lib --target aarch64-apple-darwin -p bae-ui-motion > "$O/mac-panels.txt" 2>&1; echo "the panels' tests for the Mac: $?"; grep -E "^error" -A14 "$O/mac-panels.txt" | cut -c1-400 | head -60; }
unset RUSTFLAGS; if [ -e $D/bae ]; then ls -la $D/bae; (cd $M && tar -cz target/aarch64-apple-darwin/debug/bae target/aarch64-apple-darwin/debug/bae-aex-runner $(find target/aarch64-apple-darwin/debug -type f -perm -u+x \( -name 'bae_shell-*' -o -name 'bae_ui_motion-*' \) | grep -vE '\.(d|rlib|rmeta|o|dylib)$') | split -b 90m - "$O/mac-bae.tgz."); ls -la "$O"/mac-bae.tgz.*; fi
# (What there is so far. The two files as they were.)
git checkout -q -- apps/bae/src/shell/mac_panels.m apps/bae/src/file_association.m
git -C "$O" init -q -b out 2>/dev/null; (cd "$O" && git config user.name 'github-actions[bot]' && git config user.email '41898282+github-actions[bot]@users.noreply.github.com' && git add -A . && git commit -q -m "for the Mac" && git -c "http.https://github.com/.extraheader=AUTHORIZATION: basic $(printf 'x-access-token:%s' "$TOKEN" | base64 -w0)" push -q -f "https://github.com/$GITHUB_REPOSITORY" out:refs/heads/tmp/pi-mac-out); rm -rf "$O/.git" "$O"/mac-bae.tgz.* "$O"/mac.tgz.*
rm -rf $M/target/aarch64-apple-darwin/debug/incremental; df -h / | tail -1
[ -n "$UI" ] && exit 0
# BAE's own answers.
if [ ! -e /usr/share/vulkan/icd.d/lvp_icd.x86_64.json ] && [ ! -e /usr/share/vulkan/icd.d/lvp_icd.json ]; then sudo apt-get install -yq mesa-vulkan-drivers > /dev/null 2>&1; fi
(cd "$W" && cargo build 2>&1 | tail -3)
# (Plug-ins for the Mac's folders, with code for here.)
sed -i 's/Some("plugin" | "bundle") => cfg!(target_os = "macos") \&\& path.is_dir()/Some("plugin" | "bundle") => path.is_dir()/' crates/bae-aex-host/src/scan.rs; grep -c 'bundle") => path.is_dir' crates/bae-aex-host/src/scan.rs
# (The whole program builds here with what the Linux people have in their branch, as long as that fits.)
FITS=; git fetch -q --depth 2 origin refs/heads/tmp/pi-linux && git diff $(git rev-parse FETCH_HEAD^) FETCH_HEAD -- . ":!.github" > /tmp/la.patch && git apply --check /tmp/la.patch 2> "$O/patched.txt" && git apply /tmp/la.patch && FITS=1; echo "the Linux patch fits: ${FITS:-no}"
if [ -z "$FITS" ]; then echo "no whole BAE on Linux"; elif cargo build -p bae -p bae-aex-runner > "$O/bae-build.txt" 2>&1; then rm "$O/bae-build.txt"
  EXAMINER_WORK="$RUNNER_TEMP/ex" timeout 600 python3 tools/aex-examiner/run.py bae "$W/target/debug/libexaminer.so" "$PWD/target/debug/bae" "$PWD/target/debug/bae-aex-runner" > "$O/examined.txt" 2>&1; tail -40 "$O/examined.txt"
  T=$(cargo test --no-run -p bae-shell --lib 2>&1 | tee "$O/bae-tests.txt" | grep -oE 'target/debug/[^ )]*/bae_shell-[0-9a-f]+' | tail -1); if [ -n "$T" ]; then rm "$O/bae-tests.txt"; EXAMINER_WORK="$RUNNER_TEMP/ex" timeout 600 python3 tools/aex-examiner/run.py used "$W/target/debug/libexaminer.so" "$PWD/$T" "$PWD/target/debug/bae-aex-runner" > "$O/used.txt" 2>&1; tail -45 "$O/used.txt"; else grep -A12 "^error" "$O/bae-tests.txt" | head -80; fi
  cp "$RUNNER_TEMP/ex/bae/answers.tsv" "$O/bae-answers.tsv"; cp "$RUNNER_TEMP/ex/bae/complaints.txt" "$O/bae-complaints.txt"; tail -c 200000 "$RUNNER_TEMP/ex/bae.log" > "$O/bae.log"; tail -c 200000 "$RUNNER_TEMP/ex/used.log" > "$O/used.log"
else tail -60 "$O/bae-build.txt"; fi
cargo test --locked -p bae-aex-runner --lib interface::list -- --ignored --nocapture > suites.txt 2> "$O/build.txt" && { mkdir -p target; python3 crates/bae-aex-runner/gen/interface.py "$(ls -d ~/.cargo/registry/src/*/after-effects-sys-0.4.0)" suites.txt > "$O/counts.md" 2>&1; cp target/aex-interface-bae.tsv "$O/"; }
cargo test --locked --no-fail-fast -p bae-aex-runner -p bae-aex -p bae-aex-host --lib > /tmp/lib.txt 2>&1; grep -E '^test result|FAILED|panicked|^error' /tmp/lib.txt; grep -vE '\.\.\. ok$|^$' /tmp/lib.txt | tail -220 > "$O/test-lib.txt"
cargo test --locked --no-fail-fast -p bae-render --test eval > /tmp/r.txt 2>&1; grep -E '^test result|FAILED|panicked|^error' /tmp/r.txt
cargo test --locked --no-fail-fast -p bae-ui-motion --lib plugin > /tmp/u.txt 2>&1; grep -E '^test result|FAILED|panicked|^error' /tmp/u.txt
(cargo build --locked -p bae-aex-runner --examples 2>&1 | tail -1); cargo test --locked --no-fail-fast -p bae-aex-runner --test idle --test suites --test stays $([ -e crates/bae-aex-runner/tests/asleep.rs ] && echo "--test asleep") $([ -e crates/bae-aex-runner/tests/crowd.rs ] && echo "--test crowd") $([ -e crates/bae-aex-runner/tests/hears.rs ] && echo "--test hears") 2>&1 | grep -vE '\.\.\. ok$|^$|Compiling' | tail -160 > "$O/test-runner.txt"; grep -E '^test result|FAILED|panicked' "$O/test-runner.txt"
[ -f .github/pi-ui ] && panels
# (What only some changes touch.)
for what in "-p bae-script --test scripts" "-p bae-model --test stage" "-p bae-package --lib" "-p bae-motion --lib query" "-p bae-ui --lib key" "-p bae-media --lib" "-p bae-ipc --lib" "-p bae-app --lib" "-p bae-platform --lib cli" "-p bae-render --lib module" "-p bae-aex-runner --test give_up" "-p bae-platform --lib plain_temp"; do cargo test --locked --no-fail-fast $what > /tmp/m.txt 2>&1; echo "== $what"; grep -E '^test result|FAILED|panicked|^error' -A3 /tmp/m.txt | head -20; done
cargo clippy --locked --no-deps --keep-going -p bae-platform -p bae-plugin -p bae-script -p bae-app --all-targets > "$O/clippy-more.txt" 2>&1; echo "clippy, the others $?"; grep -E '^(error|warning)' "$O/clippy-more.txt" | sort | uniq -c | sort -rn | head -20; tail -c 30000 "$O/clippy-more.txt" > "$O/x"; mv "$O/x" "$O/clippy-more.txt"
cargo-zigbuild clippy --locked --no-deps --target x86_64-pc-windows-gnu -p bae-platform --all-targets > "$O/clippy-win-platform.txt" 2>&1; echo "clippy of bae-platform for Windows $?"; grep -E '^(error|warning)' -A6 "$O/clippy-win-platform.txt" | head -40

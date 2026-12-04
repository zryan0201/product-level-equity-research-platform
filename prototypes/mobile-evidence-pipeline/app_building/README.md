# App Building Hub

This folder is the clean entrypoint for the app demo and app-building workflow.

If you are not sure what to open, start here instead of digging through `flutter_app/ios`, `flutter_app/macos`, or `Runner` files manually.

## What To Open

- `../OPEN_IN_VSCODE.command`
  Opens the one canonical VS Code workspace for the whole project.
- `../COMPANY_INTELLIGENCE_PLATFORM.code-workspace`
  The single workspace file you should use in VS Code.
- `OPEN_MACOS_IN_XCODE.command`
  Opens the macOS app workspace in Xcode.
- `OPEN_IOS_IN_XCODE.command`
  Opens the iPhone app workspace in Xcode.
- `RUN_BACKEND_API.command`
  Starts the local Python backend job API.
- `RUN_FLUTTER_CHROME_DEMO.command`
  Runs the Flutter app in Chrome for the fastest demo path.
- `RUN_FLUTTER_MACOS_DEMO.command`
  Runs the Flutter macOS app from Terminal.
- `PROJECT_OVERVIEW.html`
  Presentation-friendly overview for class demos.
- `MOBILE_AGENT_APP_ARCHITECTURE.md`
  Architecture summary for the mobile app plus agent backend.
- `VSCODE_SPLIT_VIEW_GUIDE.md`
  Exact setup for left-side code plus right-side live demo in VS Code.

## Fastest Demo Path

1. Double-click `RUN_BACKEND_API.command`
2. Double-click `RUN_FLUTTER_CHROME_DEMO.command`
3. If Xcode is healthy, you can use `OPEN_MACOS_IN_XCODE.command` instead

## Best VS Code Path

1. Double-click `../OPEN_IN_VSCODE.command`
2. Read `VSCODE_SPLIT_VIEW_GUIDE.md`
3. Run the VS Code tasks for backend plus web demo
4. Open `Simple Browser` to `http://127.0.0.1:7357`

## What This Folder Simplifies

The actual app source code still lives in:

- `../flutter_app`

The real Xcode workspaces still live in:

- `../flutter_app/macos/Runner.xcworkspace`
- `../flutter_app/ios/Runner.xcworkspace`

This folder exists so you do not have to remember those paths every time.

## Finder Cleanup Note

Inside `flutter_app`, you can safely ignore these generated folders when browsing:

- `.dart_tool`
- `build`
- `.idea`

They are normal Flutter-generated artifacts and are not the files you should open to demo the app.

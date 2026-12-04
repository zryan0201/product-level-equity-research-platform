# VS Code Split View Guide

This is the easiest way to work with the Flutter app inside VS Code while keeping code on the left and the live demo on the right.

## Best Setup

Use the workspace file:

- `FULL_PIPELINE_APP.code-workspace`

You can open it by double-clicking:

- `OPEN_IN_VSCODE.command`

## Recommended Layout

### Left side

Open one of these Flutter files:

- `Flutter App/lib/screens/discover_screen.dart`
- `Flutter App/lib/screens/mobile_agent_shell.dart`
- `Flutter App/lib/screens/company_workspace_screen.dart`

### Right side

Open a live in-editor browser preview using VS Code:

1. Start the backend task: `Backend: Mobile Job API`
2. Start the web demo task: `Flutter: Web Demo Server`
3. Open Command Palette
4. Run `Simple Browser: Show`
5. Enter:

`http://127.0.0.1:7357`

Then drag that browser tab to the right editor group.

## Why This Works Better

This approach is better than trying to embed the macOS app window inside VS Code because:

- the Flutter web demo can render inside a VS Code editor tab
- code and demo can stay side by side
- hot reload and quick iteration are easier
- you do not depend on the current Xcode simulator issue just to see the UI

## Optional Flutter Debug Path

If you want the standard Flutter debug flow instead of the in-editor browser:

- use `Run and Debug`
- select `Flutter: Chrome Demo`

That usually opens Chrome externally, so it is less ideal for the left-code/right-demo layout.

## Widget Tools

With the Flutter and Dart VS Code extensions installed, you can also use:

- Flutter Outline
- Flutter Inspector
- Dart DevTools

These help you inspect widgets while the demo is running.

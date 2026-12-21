# BuddhiAI CLI Web UI

Angular 22 thin client for the local `buddhi` loopback daemon (`http://127.0.0.1:7420`), built with `angular.lk` UI primitives, `@lucide/angular` icons, and self-hosted `@fontsource/*` typography.

## Development

Start the local daemon first:

```sh
buddhi daemon start --port 7420
```

Then install dependencies and start the dev server:

```sh
npm install
npm start
```

## Build & Verification

```sh
npm run build
npm test
npm run lint
```

Production bundles are written to `dist/web-ui/browser` and bundled by the Tauri v2 desktop wrapper under `../desktop/`.

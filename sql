
 => [build 5/6] COPY . .                                                                              3.6s
 => ERROR [build 6/6] RUN npm run build                                                               1.7s
------
 > [build 6/6] RUN npm run build:
#6 0.339
#6 0.339 > table-dependency-viewer@1.0.0 build
#6 0.339 > vite build
#6 0.339
#6 0.596 vite v7.0.5 building for production...
#6 0.667 transforming...
#6 1.425 ✓ 85 modules transformed.
#6 1.429 ✗ Build failed in 803ms
#6 1.429 error during build:
#6 1.429 Could not resolve "./HolidayCharacters.jsx" from "src/components/HolidayPreview.jsx"
#6 1.429 file: /app/src/components/HolidayPreview.jsx
#6 1.429     at getRollupError (file:///app/node_modules/rollup/dist/es/shared/parseAst.js:401:41)
#6 1.429     at error (file:///app/node_modules/rollup/dist/es/shared/parseAst.js:397:42)
#6 1.429     at ModuleLoader.handleInvalidResolvedId (file:///app/node_modules/rollup/dist/es/shared/node-entry.js:21442:24)
#6 1.429     at file:///app/node_modules/rollup/dist/es/shared/node-entry.js:21402:26
------
failed to solve: rpc error: code = Unknown desc = process "/bin/sh -c npm run build" did not complete successfully: exit code: 1

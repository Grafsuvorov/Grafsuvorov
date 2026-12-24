> CACHED [table-dependency-viewer_api stage-1  2/10] WORKDIR /app                   0.0s
 => CANCELED [table-dependency-viewer_api stage-1  3/10] RUN apt-get update && apt-  15.8s
 => [table-dependency-viewer_api node 2/2] RUN npm config set proxy http://rgm-s-rtp  2.4s
 => [table-dependency-viewer_frontend build 3/6] COPY package*.json ./                0.7s
 => [table-dependency-viewer_frontend build 4/6] RUN npm config set proxy http://rgm  8.0s
 => [table-dependency-viewer_frontend build 5/6] COPY . .                             3.6s
 => ERROR [table-dependency-viewer_frontend build 6/6] RUN npm run build              1.6s
------
 > [table-dependency-viewer_frontend build 6/6] RUN npm run build:
#10 0.333
#10 0.333 > table-dependency-viewer@1.0.0 build
#10 0.333 > vite build
#10 0.333
#10 0.573 vite v7.0.5 building for production...
#10 0.641 transforming...
#10 1.413 ✓ 110 modules transformed.
#10 1.416 ✗ Build failed in 815ms
#10 1.416 error during build:
#10 1.416 Could not resolve "./AirflowTaskErrors.jsx" from "src/components/DevMetaAdminPage    .jsx"
#10 1.416 file: /app/src/components/DevMetaAdminPage.jsx
#10 1.416     at getRollupError (file:///app/node_modules/rollup/dist/es/shared/parseAst.js    :401:41)
#10 1.416     at error (file:///app/node_modules/rollup/dist/es/shared/parseAst.js:397:42)
#10 1.416     at ModuleLoader.handleInvalidResolvedId (file:///app/node_modules/rollup/dist    /es/shared/node-entry.js:21442:24)
#10 1.416     at file:///app/node_modules/rollup/dist/es/shared/node-entry.js:21402:26
------
failed to solve: rpc error: code = Unknown desc = process "/bin/sh -c npm run build" did no    t complete successfully: exit code: 1

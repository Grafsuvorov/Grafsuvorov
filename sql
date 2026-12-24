 => CANCELED [table-dependency-viewer_api stage-1  3/10] RUN apt-get upd  20.3s
 => [table-dependency-viewer_api node 2/2] RUN npm config set proxy http:  2.1s
 => [table-dependency-viewer_frontend build 3/6] COPY package*.json ./     0.6s
 => [table-dependency-viewer_frontend build 4/6] RUN npm config set prox  11.7s
 => [table-dependency-viewer_frontend build 5/6] COPY . .                  4.7s
 => ERROR [table-dependency-viewer_frontend build 6/6] RUN npm run build   1.8s
------
 > [table-dependency-viewer_frontend build 6/6] RUN npm run build:
#9 0.350
#9 0.350 > table-dependency-viewer@1.0.0 build
#9 0.350 > vite build
#9 0.350
#9 0.637 vite v7.0.5 building for production...
#9 0.707 transforming...
#9 1.590 ✓ 116 modules transformed.
#9 1.592 ✗ Build failed in 925ms
#9 1.592 error during build:
#9 1.592 Could not resolve "../utils/prototypeEntityMove.js" from "src/component           s/AdminPrototypeReviewPage.jsx"
#9 1.592 file: /app/src/components/AdminPrototypeReviewPage.jsx
#9 1.592     at getRollupError (file:///app/node_modules/rollup/dist/es/shared/p           arseAst.js:401:41)
#9 1.592     at error (file:///app/node_modules/rollup/dist/es/shared/parseAst.j           s:397:42)
#9 1.592     at ModuleLoader.handleInvalidResolvedId (file:///app/node_modules/r           ollup/dist/es/shared/node-entry.js:21442:24)
#9 1.592     at file:///app/node_modules/rollup/dist/es/shared/node-entry.js:214           02:26
------
failed to solve: rpc error: code = Unknown desc = process "/bin/sh -c npm run bu           ild" did not complete successfully: exit code: 1

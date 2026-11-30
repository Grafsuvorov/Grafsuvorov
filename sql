deleted: sha256:2b250b3af9871285328b3141fc6260c543952d4143e22c666638ce90dc7db689
deleted: sha256:15f1c8eb1ab18eae260c7fb6296434cbe1ff0e1e30fd814ae92a80dd54005e62
deleted: sha256:c154b5ff585eb6badd2d1047671ae3c6eb0a032c4c3d0bbacfe7ca21d8dee9a4
deleted: sha256:04f13587add7f65009bfcb6c7992499785f2dc05217131ac1342a6b0ad6fd14b
deleted: sha256:01c2cb9bdec343afdc76c755efc5c44af090cad04bcbf34416156ded607fa8e0
deleted: sha256:a43c5c602d38aa87153f85c62a502a3e4354c3890497510f796ce86f855e849d
deleted: sha256:06665be830d71c4e39941ac6d93b79d497654ffc42ce3a6c1458802fa98ce6a9
deleted: sha256:57fd91480ded8fa8c01ef5391654f4563797b3ca9b24758550b899881389ede5
deleted: sha256:805ffec4c8f392d5adf8c833b256593fbfb84c653abe8413732b438c7e620a25
deleted: sha256:4a7c169a46a7f7f04f6105fdc77fffa89a1d20c66828aa680a0bbd76ef1c204b
deleted: sha256:9cf32b6b558541c55244af36fa67aaa8c2c2d909ec77391a2beb46e3f9ae3093
deleted: sha256:5df6c057b327b0acbc165ed9653dc3273b0f2614694ee7564f9d1ab4a33467df
deleted: sha256:9a4f9fc9e14339f47195930bbe4389959d45b5331d2f17acae5cbd2381cc5796
deleted: sha256:d44037d5795586b97b97ac79a3bdc9f8445c74b6791a1a364e9e5fb976a14f0d
deleted: sha256:ef79687fe73d90d7f4e437fd2e7922ced0096356a0442f1a0a6dcdad869e5c8a
deleted: sha256:d212ddccf73add4e6f9f94e927f2ef47a56e86b2a528c6047e29367bfc944bc7
deleted: sha256:0d659dac86e824138a570de6f6d3c43bf76a600f7fcfa548071551614b4f1eca
deleted: sha256:3cc19dfc79868f7e8137db5cca35525ebe5d11697c164c33584b840e20134c33
deleted: sha256:ee7e9005f711de250202740ca2f201c1e3431ae52dd84f62252607f34599c556
deleted: sha256:4dddc9fd74058496a0d0eec9976d38baf4381ac0616fa256a873c1cea082d46a
deleted: sha256:e6e65f1a9d9e6120837eb87e3b506e98d55f3931f14d1deb1ec2bc00491e90df
deleted: sha256:633dc90f6964007615075267f539beb83815b60cf425e22943dc91e3ce62b87b
deleted: sha256:974fe1ec5d3e5893cd2fdfe5b94f793e727ed9754d8780afe873578f9e86a1e6

Total reclaimed space: 26.31GB
[root@rgm-s-dwhapp01 table-dependency-viewer]# docker compose build --no-cache frontend
[+] Building 17.9s (10/12)
 => [internal] load build definition from Dockerfile                                                  0.0s
 => => transferring dockerfile: 676B                                                                  0.0s
 => [internal] load metadata for docker.io/library/node:20-alpine                                     1.7s
 => [internal] load .dockerignore                                                                     0.1s
 => => transferring context: 162B                                                                     0.0s
 => [build 1/6] FROM docker.io/library/node:20-alpine@sha256:fb4cd12c85ee03686f6af5362a0b0d56d50c58a  0.0s
 => [internal] load build context                                                                     2.2s
 => => transferring context: 137.93MB                                                                 2.1s
 => CACHED [build 2/6] WORKDIR /app                                                                   0.0s
 => [build 3/6] COPY package*.json ./                                                                 0.9s
 => [build 4/6] RUN npm config set proxy http://rgm-s-rtproxnlb01.hq.root.ad:1010  && npm config set  8.5s
 => [build 5/6] COPY . .                                                                              3.2s
 => ERROR [build 6/6] RUN npm run build                                                               1.1s
------
 > [build 6/6] RUN npm run build:
#6 0.326
#6 0.326 > table-dependency-viewer@1.0.0 build
#6 0.326 > vite build
#6 0.326
#6 0.561 vite v7.0.5 building for production...
#6 0.631 transforming...
#6 0.896 ✓ 24 modules transformed.
#6 0.899 ✗ Build failed in 309ms
#6 0.899 error during build:
#6 0.899 Could not resolve "./utils/holidayTheme.js" from "src/App.jsx"
#6 0.899 file: /app/src/App.jsx
#6 0.899     at getRollupError (file:///app/node_modules/rollup/dist/es/shared/parseAst.js:401:41)
#6 0.899     at error (file:///app/node_modules/rollup/dist/es/shared/parseAst.js:397:42)
#6 0.899     at ModuleLoader.handleInvalidResolvedId (file:///app/node_modules/rollup/dist/es/shared/node-entry.js:21442:24)
#6 0.899     at file:///app/node_modules/rollup/dist/es/shared/node-entry.js:21402:26
------
failed to solve: rpc error: code = Unknown desc = process "/bin/sh -c npm run build" did not complete successfully: exit code: 1

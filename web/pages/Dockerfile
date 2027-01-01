# The service that looks at web pages for web chats (server.mjs, README.md). docker build web/pages
FROM node:24-bookworm-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl fontconfig fonts-liberation fonts-noto-core fonts-noto-cjk fonts-noto-color-emoji \
 && rm -rf /var/lib/apt/lists/*
# Blood Browser, at a fixed version, checked against the hash of what npm serves for it (as backend/primnox2/integrations/blood.py does for the app).
ARG VERSION=0.1.14
ARG SHA512=ad2d283136fee1175565466be1485aa6f16b75cdf57dfa808d8cfe8f565e6ce7b60e00ba0143b7685f30ddeef0da441d18039888c793babd91b5c2385b507961
RUN cd /tmp \
 && curl -fsSLo b.tgz "https://registry.npmjs.org/@context-dot-dev/blood-browser-linux-x64/-/blood-browser-linux-x64-${VERSION}.tgz" \
 && echo "${SHA512}  b.tgz" | sha512sum -c - \
 && tar -xzf b.tgz package/bin/blood-browser package/LICENSE package/NOTICES.txt \
 && install -m 755 package/bin/blood-browser /opt/blood-browser \
 && install -D -m 644 -t /opt/blood-browser-notices package/LICENSE package/NOTICES.txt \
 && rm -rf /tmp/b.tgz /tmp/package
COPY server.mjs /opt/pages/server.mjs
USER node
ENV NODE_ENV=production
EXPOSE 8080
CMD ["node", "/opt/pages/server.mjs"]

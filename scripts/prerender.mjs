import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createServer } from 'vite';
import {
  DEFAULT_OG_IMAGE,
  DEFAULT_OG_IMAGE_ALT,
  getSeoForPath,
  PRERENDER_ROUTES,
  SITE_ORIGIN,
} from '../src/config/seoRoutes.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const rootDir = path.resolve(__dirname, '..');
const distDir = path.join(rootDir, 'dist');

function escapeAttr(val) {
  return String(val)
    .replaceAll('&', '&amp;')
    .replaceAll('"', '&quot;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;');
}

function buildSeoHeadTags(routePath) {
  const seo = getSeoForPath(routePath);
  const canonicalUrl = `${SITE_ORIGIN}${seo.canonicalPath === '/' ? '/' : seo.canonicalPath}`;
  const tags = [
    `<title>${escapeAttr(seo.title)}</title>`,
    `<meta name="description" content="${escapeAttr(seo.description)}" />`,
    `<link rel="canonical" href="${escapeAttr(canonicalUrl)}" />`,
    seo.noindex ? '<meta name="robots" content="noindex, nofollow" />' : '',
    '<meta property="og:site_name" content="Auvyrix" />',
    `<meta property="og:title" content="${escapeAttr(seo.title)}" />`,
    `<meta property="og:description" content="${escapeAttr(seo.description)}" />`,
    `<meta property="og:type" content="${escapeAttr(seo.ogType || 'website')}" />`,
    `<meta property="og:url" content="${escapeAttr(canonicalUrl)}" />`,
    `<meta property="og:image" content="${escapeAttr(DEFAULT_OG_IMAGE)}" />`,
    '<meta property="og:image:width" content="1200" />',
    '<meta property="og:image:height" content="630" />',
    `<meta property="og:image:alt" content="${escapeAttr(DEFAULT_OG_IMAGE_ALT)}" />`,
    '<meta name="twitter:card" content="summary_large_image" />',
    `<meta name="twitter:title" content="${escapeAttr(seo.title)}" />`,
    `<meta name="twitter:description" content="${escapeAttr(seo.description)}" />`,
    `<meta name="twitter:image" content="${escapeAttr(DEFAULT_OG_IMAGE)}" />`,
  ].filter(Boolean);
  return tags.join('\n    ');
}

function injectRouteHtml(templateHtml, routePath, appHtml) {
  let result = templateHtml;
  result = result.replace(/<title>[\s\S]*?<\/title>/i, '');
  result = result.replace(/<meta\s+name=["']description["'][\s\S]*?\/>/i, '');
  result = result.replace('</head>', `    ${buildSeoHeadTags(routePath)}\n  </head>`);
  result = result.replace('<div id="root"></div>', `<div id="root">${appHtml}</div>`);
  return result;
}

async function main() {
  const baseHtml = fs.readFileSync(path.join(distDir, 'index.html'), 'utf-8');
  const vite = await createServer({
    root: rootDir,
    logLevel: 'silent',
    server: { middlewareMode: true },
    appType: 'custom',
  });

  try {
    const { renderRouteToHtml } = await vite.ssrLoadModule('/src/ssr-entry.jsx');
    for (const route of PRERENDER_ROUTES) {
      const renderedApp = await renderRouteToHtml(route);
      const finalHtml = injectRouteHtml(baseHtml, route, renderedApp);

      let outFile;
      if (route === '/') {
        outFile = path.join(distDir, 'index.html');
      } else if (route === '/404') {
        outFile = path.join(distDir, '404.html');
      } else {
        const subDir = path.join(distDir, route.replace(/^\/+/, ''));
        fs.mkdirSync(subDir, { recursive: true });
        outFile = path.join(subDir, 'index.html');
      }
      fs.writeFileSync(outFile, finalHtml, 'utf-8');
    }
    console.log(`Pre-rendered ${PRERENDER_ROUTES.length} routes into dist/.`);
  } finally {
    await vite.close();
  }
}

main().catch((err) => {
  console.error('Pre-render failed:', err);
  process.exit(1);
});

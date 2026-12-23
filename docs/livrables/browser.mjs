// Navigateur commun aux captures, au PDF et à la vidéo : Chromium du cache Playwright
// (CHROMIUM_PATH pour en imposer un autre), sans téléchargement.
import { chromium } from 'playwright-core';
import { existsSync, readdirSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';

function findChromium() {
  if (process.env.CHROMIUM_PATH) return process.env.CHROMIUM_PATH;
  const cache = join(homedir(), 'Library/Caches/ms-playwright');
  const dirs = existsSync(cache) ? readdirSync(cache).filter((d) => /^chromium-\d+$/.test(d)).sort().reverse() : [];
  for (const d of dirs) {
    const mac = join(cache, d, 'chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing');
    const linux = join(cache, d, 'chrome-linux/chrome');
    for (const p of [mac, linux]) if (existsSync(p)) return p;
  }
  return undefined; // Playwright cherche alors son propre navigateur
}

export const launch = (opts = {}) => chromium.launch({ executablePath: findChromium(), ...opts });
export const APP = process.env.APP_URL ?? 'https://immoscope-ai.web.app';
export const AIRFLOW = process.env.AIRFLOW_URL ?? 'https://immoscope-airflow.web.app';
export const KIBANA = process.env.KIBANA_URL ?? 'https://immoscope-kibana.web.app';

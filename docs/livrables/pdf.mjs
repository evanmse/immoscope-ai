// rapport.html -> ImmoScope_AI_rapport.pdf (A4, numéros de page), puis vérifie la limite de 10 pages.
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { launch } from './browser.mjs';

const browser = await launch();
const page = await browser.newPage();
await page.goto(pathToFileURL('rapport.html').href, { waitUntil: 'load' });
await page.pdf({
  path: 'ImmoScope_AI_rapport.pdf', format: 'A4', printBackground: true, preferCSSPageSize: true,
  displayHeaderFooter: true, headerTemplate: '<span></span>',
  footerTemplate: '<div style="width:100%;font-size:7pt;color:#7f8797;padding:0 15mm;display:flex;justify-content:space-between">'
    + '<span>ImmoScope AI - projet Big Data</span><span><span class="pageNumber"></span> / <span class="totalPages"></span></span></div>',
});
await browser.close();
const pages = (readFileSync('ImmoScope_AI_rapport.pdf', 'latin1').match(/\/Type\s*\/Page[^s]/g) || []).length;
console.log(`ImmoScope_AI_rapport.pdf : ${pages} pages${pages > 10 ? ' (au-delà de la limite de 10 !)' : ''}`);
if (pages > 10) process.exitCode = 1;

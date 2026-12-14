const { chromium } = require('/home/superl/server/hax-ipv6/node_modules/playwright-core');
const COOKIES = [
  { name: 'mb_session', value: 'XwWGRvauFoCmXa4BW62G9lPfU1Iop4QmnocrmfG0bIs', domain: '.s.eus', path: '/', httpOnly: true, secure: true },
  { name: 'mb_locale', value: 'en', domain: '.s.eus', path: '/', secure: true },
];
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const NAME = process.argv[2] || 'pfs-acme';

(async () => {
  const ctx = await chromium.launchPersistentContext('/tmp/seus-prof', {
    headless: false,
    executablePath: '/home/superl/.cache/ms-playwright/chromium-1255/chrome-linux64/chrome',
    viewport: { width: 1400, height: 1000 },
    locale: 'en-US',
    args: ['--no-sandbox', '--proxy-server=socks5://127.0.0.1:11090'],
  });
  await ctx.addCookies(COOKIES);
  const page = ctx.pages()[0] || await ctx.newPage();
  const step = (m) => console.log('STEP:', m);

  await page.goto('https://s.eus/en/domains/register', { timeout: 90000 });
  await sleep(3000);
  await page.evaluate(() => [...document.querySelectorAll('button')].find(e => (e.innerText || '').trim() === 'Create now')?.click());
  await sleep(5000);

  // 1 后缀
  await page.evaluate(() => {
    [...document.querySelectorAll('button')].find(e => (e.innerText || '').includes('is-a.si') && /SEC/.test(e.innerText))?.click();
  });
  await sleep(1200);
  await page.evaluate(() => [...document.querySelectorAll('button')].find(e => (e.innerText || '').trim() === 'Next')?.click());
  await sleep(4000);
  step('suffix done');

  // 2 名称
  await page.waitForSelector('css=input[id="domain-label"]', { timeout: 20000 });
  await page.fill('css=input[id="domain-label"]', NAME);
  for (let i = 0; i < 25; i++) {
    await sleep(1000);
    const dis = await page.evaluate(() => {
      const b = [...document.querySelectorAll('button')].find(e => (e.innerText || '').trim() === 'Next');
      return b ? b.disabled : true;
    });
    if (!dis) break;
  }
  const avail = await page.evaluate(() => (document.body.innerText.match(/Available|taken|invalid/gi) || []).join(','));
  step(`name ${NAME} -> ${avail}`);
  await page.evaluate(() => [...document.querySelectorAll('button')].find(e => (e.innerText || '').trim() === 'Next')?.click());
  await sleep(4000);

  // 3 年限
  await page.evaluate(() => {
    const b = [...document.querySelectorAll('button')].find(e => /^1 yr/.test((e.innerText || '').trim()));
    if (b) b.click();
  });
  await sleep(600);
  await page.evaluate(() => [...document.querySelectorAll('button')].find(e => (e.innerText || '').trim() === 'Next')?.click());
  await sleep(4500);

  // 4 联系人：已有联系人会预选，直接 Next
  const hasCity = await page.evaluate(() => !!document.querySelector('#wizard-whois-city'));
  if (hasCity) {
    await page.fill('css=input[id="wizard-whois-city"]', 'Wuhan');
    await page.fill('css=input[id="wizard-whois-province"]', 'Hubei');
    await page.fill('css=input[id="wizard-whois-firstName"]', 'YG');
    await page.fill('css=input[id="wizard-whois-lastName"]', 'Cloud');
    await page.fill('css=input[id="wizard-whois-email"]', 'vcduping@gmail.com');
    await page.evaluate(() => {
      const el = [...document.querySelectorAll('button,[role="combobox"]')].find(e => /Select a country/i.test(e.innerText || ''));
      if (el) el.click();
    });
    await sleep(1500);
    await page.evaluate(() => {
      const opt = [...document.querySelectorAll('button,[role="option"]')].find(e => /China \(CN\)/.test(e.innerText || ''));
      if (opt) opt.click();
    });
    await sleep(800);
  }
  await page.evaluate(() => [...document.querySelectorAll('button')].find(e => (e.innerText || '').trim() === 'Next')?.click());
  await sleep(4500);
  step('contact done');

  // 5 复核 + 勾选
  const t = await page.evaluate(() => document.body.innerText);
  const i = t.indexOf('Review and confirm');
  console.log('REVIEW>>', i >= 0 ? t.slice(i, i + 400).replace(/\n{2,}/g, ' | ') : t.slice(0, 300).replace(/\n{2,}/g, ' | '));

  await page.evaluate(() => {
    document.querySelectorAll('button[role="checkbox"], input[type="checkbox"]').forEach(b => {
      const on = b.getAttribute('aria-checked') === 'true' || b.checked === true;
      if (!on) b.click();
    });
  });
  await sleep(1500);
  const btn = await page.evaluate(() => {
    const b = [...document.querySelectorAll('button')].find(e => (e.innerText || '').trim() === 'Pay & register');
    return b ? { disabled: b.disabled } : null;
  });
  console.log('pay button:', JSON.stringify(btn));
  if (btn && !btn.disabled) {
    await page.evaluate(() => [...document.querySelectorAll('button')].find(e => (e.innerText || '').trim() === 'Pay & register')?.click());
    await sleep(15000);
    console.log('AFTER>>', (await page.evaluate(() => document.body.innerText)).slice(0, 400).replace(/\n{2,}/g, ' | '));
  }
  await page.screenshot({ path: '/tmp/pfs-registered.png' });
  await ctx.close();
})();

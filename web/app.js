'use strict';

const pages = {
  'market-overview': ['Market Overview'],
  general: ['General News', 'Sector developments across industrials, aerospace and defense.'],
  'company-news': ['Company News', 'Business updates from saved digests. Use the company filter to follow a single name.'],
  acquisitions: ['Acquisitions', 'Follow the GE Aerospace–CPP transaction and other deals at different stages of evidence.'],
  'weekly-recap': ['Weekly Recap'],
  'saved-stories': ['Saved Stories'],
  portfolio: ['Portfolio', 'Manage the companies covered in your daily briefing. Open a company for market data and saved news.'],
};
const evidenceLabels = new Map([
  ['confirmed', 'Confirmed'],
  ['official_process', 'Official process'],
  ['reported_talks', 'Reported talks'],
  ['attributed_speculation', 'Attributed speculation'],
  ['strategic_hypothesis', 'Strategic hypothesis'],
]);
const dealGroups = [
  ['cpp', 'GE Aerospace–CPP', 'Updates on the proposed acquisition of Consolidated Precision Products.'],
  ['active', 'Other active deals', 'Confirmed announcements and updates on other transactions.'],
  ['potential', 'Potential acquisitions', 'Possible deals, from official processes and reported talks to speculation and hypotheses.'],
];
const bookmarkKey = 'market-briefing.saved-stories.v1';
const marketIndices = [
  ['spx', 'S&P 500', 'SP:SPX'],
  ['ixic', 'Nasdaq Composite', 'NASDAQ:IXIC'],
  ['dji', 'Dow Jones Industrial Average', 'DJ:DJI'],
  ['rut', 'Russell 2000', 'CBOEFTSE:RUT'],
];
const widgetBase = 'https://s3.tradingview.com/external-embedding/';
const widgets = {
  quote: { label: 'Market snapshot', script: 'embed-widget-symbol-info.js',
    settings: { colorTheme: 'light', width: '100%', isTransparent: false } },
  chart: { label: 'Stock chart', script: 'embed-widget-advanced-chart.js',
    settings: { autosize: true, interval: 'D', timezone: 'America/New_York', theme: 'light',
      style: '1', allow_symbol_change: false, withdateranges: true, hide_side_toolbar: true,
      hide_top_toolbar: false, save_image: false } },
  financials: { label: 'Key financials', script: 'embed-widget-financials.js',
    settings: { colorTheme: 'light', width: '100%', height: '100%', displayMode: 'regular',
      isTransparent: false } },
};
const digestDateFormat = new Intl.DateTimeFormat('en-US', {
  month: 'long', day: 'numeric', year: 'numeric', timeZone: 'UTC',
});
const generationFormat = new Intl.DateTimeFormat('en-US', {
  month: 'short', day: 'numeric', year: 'numeric', hour: 'numeric', minute: '2-digit',
  timeZone: 'America/New_York', timeZoneName: 'short',
});
const view = document.getElementById('view');
const main = document.getElementById('main-content');
const navLinks = document.querySelectorAll('.nav-links a');
const refreshNotice = document.getElementById('dashboard-refresh');
let state = null;
let stateLoading = false;
let stateError = '';
let companyFilter = '';
let portfolioNotice = null;
let editingWatchlist = false;
let routeController;
let widgetId = 0;

function element(tag, className, content) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (content !== undefined) node.textContent = content;
  return node;
}

function link(href, text, className) {
  const node = element('a', className, text);
  node.href = href;
  return node;
}

function externalLink(href, text, className) {
  const node = link(href, text, className);
  node.target = '_blank';
  node.rel = 'noopener noreferrer';
  return node;
}

function button(text, className = 'button', action) {
  const node = element('button', className, text);
  node.type = 'button';
  if (action) node.addEventListener('click', action);
  return node;
}

function normalizeSymbol(value) {
  const symbol = value.trim();
  return /^[A-Za-z][A-Za-z0-9_]{0,15}:[A-Za-z0-9][A-Za-z0-9._-]{0,19}$/.test(symbol)
    ? symbol.toUpperCase() : '';
}

function companyPath(symbol) {
  return '#/company/' + encodeURIComponent(symbol);
}

function currentRoute() {
  const hash = location.hash;
  if (!hash || hash === '#') return { page: 'general' };
  const path = hash.slice(2);
  if (hash.startsWith('#/') && Object.hasOwn(pages, path)) return { page: path };
  if (hash.startsWith('#/company/')) {
    try {
      return { page: 'company', symbol: normalizeSymbol(decodeURIComponent(hash.slice(10))) };
    } catch {
      return { page: 'company', symbol: '' };
    }
  }
  return { page: 'missing' };
}

async function requestJSON(path, options = {}) {
  let response;
  try {
    response = await fetch(path, { cache: 'no-store', ...options });
  } catch (error) {
    if (error.name === 'AbortError') throw error;
    throw new Error('Could not reach the local dashboard. Check that the server is running and try again.');
  }
  const data = await response.json().catch(() => null);
  if (!response.ok || !data) {
    const error = new Error(data?.error || 'The local dashboard could not complete the request.');
    error.status = response.status;
    throw error;
  }
  return data;
}

function displayDate(value) {
  const day = typeof value === 'string' && value.match(/^\d{4}-\d{2}-\d{2}(?=$|T)/)?.[0];
  if (!day) return '';
  const date = new Date(day + 'T00:00:00Z');
  return Number.isNaN(date.getTime()) ? '' : digestDateFormat.format(date);
}

function renderEdition() {
  const edition = document.querySelector('.edition');
  const date = document.getElementById('edition-date');
  const generated = document.getElementById('edition-generated');
  const status = document.getElementById('edition-status');
  const savedDay = displayDate(state?.latest_date);
  date.hidden = !savedDay;
  if (savedDay) {
    date.textContent = savedDay;
    date.dateTime = state.latest_date;
  }
  const generatedAt = new Date(state?.generated_at || NaN);
  generated.hidden = Number.isNaN(generatedAt.getTime());
  if (!generated.hidden) generated.textContent = 'Generated ' + generationFormat.format(generatedAt);
  if (!state) {
    edition.dataset.tone = stateError ? 'error' : 'waiting';
    status.textContent = stateError ? 'Saved digest unavailable.' : 'Checking for a saved digest…';
  } else {
    const freshness = typeof state.status === 'string' ? state.status.trim() : '';
    const stale = freshness.includes('newer digest is due');
    const fallback = savedDay ? 'Digest freshness is unavailable.' : 'No daily digest has been saved yet.';
    edition.dataset.tone = stale ? 'stale' : savedDay && freshness ? 'ready' : 'waiting';
    status.textContent = stale ? 'A newer digest is due.' : freshness || fallback;
  }
}

function statePanel(title, description, { loading = false, error = false, action = null } = {}) {
  const panel = element('div', 'state-panel' + (error ? ' state-error' : ''));
  if (loading || error) panel.setAttribute('role', error ? 'alert' : 'status');
  panel.append(element('p', 'state-title', title));
  if (description) panel.append(element('p', '', description));
  if (action) panel.append(action);
  return panel;
}

function renderRefreshNotice() {
  refreshNotice.replaceChildren();
  if (state && stateError) {
    const retry = button(stateLoading ? 'Refreshing…' : 'Retry', 'button', loadState);
    retry.disabled = stateLoading || editingWatchlist;
    refreshNotice.append(statePanel('Dashboard data could not refresh', stateError, { error: true, action: retry }));
  }
}

async function loadState() {
  if (stateLoading || editingWatchlist) return;
  stateLoading = true;
  if (!state) stateError = '';
  renderRoute();
  try {
    state = await requestJSON('/api/state');
    stateError = '';
  } catch (error) {
    stateError = error.message;
  } finally {
    stateLoading = false;
    renderRoute();
  }
}

function pageHeading(title, description = '', side = null) {
  const header = element('header', 'page-heading');
  const copy = element('div');
  const heading = element('h1', 'view-title', title);
  heading.tabIndex = -1;
  copy.append(heading);
  if (description) copy.append(element('p', 'page-description', description));
  header.append(copy);
  if (side) header.append(side);
  return header;
}

function sectionHeading(title, description) {
  const header = element('header', 'section-heading');
  header.append(element('h2', 'section-title', title));
  if (description) header.append(element('p', '', description));
  return header;
}

function storySources(urls) {
  const sources = [];
  for (const url of urls) {
    try {
      const parsed = new URL(url);
      if (!['https:', 'http:'].includes(parsed.protocol) || parsed.username || parsed.password) continue;
      sources.push({ href: parsed.href, label: parsed.hostname.replace(/^www\./, '') });
    } catch {
      // Invalid saved URLs are omitted.
    }
  }
  return sources;
}

function labeledDate(label, value) {
  const formatted = displayDate(value);
  if (!formatted) return null;
  const span = element('span', '', label + ' ');
  const time = element('time', '', formatted);
  time.dateTime = value;
  span.append(time);
  return span;
}

function evidenceDetails(story) {
  const details = element('details', 'evidence');
  details.append(element('summary', '', 'Evidence notes'));
  if (story.uncertainties.length) {
    const list = element('ul');
    for (const uncertainty of story.uncertainties) list.append(element('li', '', uncertainty));
    details.append(list);
  }
  const metrics = story.metrics.filter(metric => metric.value !== null);
  if (metrics.length) {
    const list = element('ul');
    for (const metric of metrics) {
      const value = [metric.value, metric.units].filter(part => part !== null).join(' ');
      const qualifier = [metric.as_of, metric.basis].filter(Boolean).join(' · ');
      list.append(element('li', '', `${metric.name} — ${value}${qualifier ? ` (${qualifier})` : ''}`));
    }
    details.append(list);
  }
  return details.children.length > 1 ? details : null;
}

function readBookmarks() {
  const raw = localStorage.getItem(bookmarkKey);
  const stories = raw === null ? [] : JSON.parse(raw);
  if (!Array.isArray(stories) || stories.some(story => !story || typeof story.id !== 'string'
      || typeof story.headline !== 'string' || !Array.isArray(story.source_urls))) {
    throw new Error('Invalid bookmark list');
  }
  return stories;
}

function updateBookmarkButton(control, saved) {
  control.textContent = saved ? 'Remove bookmark' : 'Save for Later';
}

function bookmarkControls(story) {
  const id = story.bookmarkId || story.id;
  const container = element('div', 'bookmark-controls');
  const feedback = element('p', 'bookmark-feedback');
  feedback.setAttribute('role', 'status');
  const control = button('Save for Later', 'button', () => {
    try {
      const stories = readBookmarks();
      const saved = stories.some(item => item.id === id);
      const next = saved ? stories.filter(item => item.id !== id) : [{ ...story, id }, ...stories];
      localStorage.setItem(bookmarkKey, JSON.stringify(next));
      if (currentRoute().page === 'saved-stories') {
        renderRoute(true);
        return;
      }
      for (const copy of view.querySelectorAll('[data-bookmark-id]')) {
        if (copy.dataset.bookmarkId === id) updateBookmarkButton(copy, !saved);
      }
      feedback.textContent = saved ? 'Bookmark removed.' : 'Story saved.';
    } catch {
      feedback.textContent = 'Could not update this bookmark. Check your browser storage settings.';
    }
  });
  control.dataset.bookmarkId = id;
  try {
    updateBookmarkButton(control, readBookmarks().some(item => item.id === id));
  } catch {
    control.disabled = true;
    feedback.textContent = 'Bookmarks are unavailable in this browser.';
  }
  container.append(control, feedback);
  return container;
}

function renderSavedStories() {
  view.append(pageHeading('Saved Stories', 'Bookmarks saved in this browser.'));
  try {
    view.append(storyList(readBookmarks(), 'No saved stories yet',
      'Use Save for Later on any story card to keep it here.', 'h2'));
  } catch {
    view.append(statePanel('Bookmarks unavailable', 'Check your browser storage settings.', { error: true }));
  }
}

function storyCard(story, titleTag) {
  const card = element('article', 'story');
  card.id = 'story-' + story.id;
  const badges = element('div', 'story-badges');
  const confirmed = story.status === 'confirmed';
  const label = confirmed && story.ui_category === 'acquisitions' ? 'Confirmed update'
    : evidenceLabels.get(story.status) || 'Evidence status unavailable';
  badges.append(element('span', 'badge ' + (confirmed ? 'badge-confirmed' : 'badge-deal'), label),
    element('span', 'badge badge-category', story.category));
  const sources = storySources(story.source_urls);
  const title = element(titleTag, 'story-title');
  if (sources.length) title.append(externalLink(sources[0].href, story.headline));
  else title.textContent = story.headline;
  const dates = element('div', 'story-dates');
  for (const date of [labeledDate('Published', story.published_at), labeledDate('Digest', story.digest_date)]) {
    if (date) dates.append(date);
  }
  const impact = element('p', 'story-impact');
  impact.append(element('strong', '', 'Why it matters '), story.why_it_matters);
  card.append(badges, title, dates, element('p', 'story-summary', story.summary), impact);
  const evidence = evidenceDetails(story);
  if (evidence) card.append(evidence);
  const footer = element('footer', 'story-footer');
  const sourcesRow = element('div', 'story-sources');
  sourcesRow.append(element('span', 'source-label', sources.length ? 'Sources' : 'Source link unavailable'));
  for (const [index, source] of sources.entries()) {
    const anchor = externalLink(source.href, `${source.label} ↗`);
    anchor.setAttribute('aria-label', `Source ${index + 1} from ${source.label}, opens in a new tab`);
    sourcesRow.append(anchor);
  }
  footer.append(sourcesRow, bookmarkControls(story));
  card.append(footer);
  return card;
}

function storyList(stories, emptyTitle, emptyDescription, titleTag = 'h3') {
  if (!stories.length) return statePanel(emptyTitle, emptyDescription);
  const grid = element('div', 'news-grid');
  for (const story of stories) grid.append(storyCard(story, titleTag));
  return grid;
}

function dealSections(stories) {
  const groups = { cpp: [], active: [], potential: [] };
  for (const item of stories) {
    if (item.acquisition_group === 'cpp' || item.section === 'cpp_watch') groups.cpp.push(item);
    else if (item.acquisition_group === 'active' && item.status === 'confirmed') groups.active.push(item);
    else groups.potential.push(item);
  }
  const sections = element('div', 'stack');
  for (const [group, title, description] of dealGroups) {
    const section = element('section');
    section.append(sectionHeading(title, description), storyList(groups[group], 'No saved updates',
      state.latest_date ? '' : 'Updates appear here after a daily digest is saved.'));
    sections.append(section);
  }
  return sections;
}

function renderWeeklyRecap() {
  const recap = state.weekly_recap;
  const dates = displayDate(recap.start_date) + ' to ' + displayDate(recap.end_date);
  view.append(pageHeading('Weekly Recap', dates + ' · ' + recap.covered_days + ' of 7 daily briefings saved'));
  if (!recap.groups.length) {
    view.append(statePanel('Your watchlist is empty', 'Add a company in Portfolio to see its recap.'));
    return;
  }
  const sections = element('div', 'stack');
  for (const { company, stories } of recap.groups) {
    const section = element('section');
    const companyStories = stories.map(story => ({ ...story, bookmarkId: story.id, id: company.symbol + '-' + story.id }));
    section.append(sectionHeading(company.name), storyList(companyStories, 'No saved stories for this company',
      'Stories appear here when a saved briefing in this date range covers the company.'));
    sections.append(section);
  }
  view.append(sections);
}

function renderNews(page) {
  const [title, description] = pages[page];
  if (page === 'acquisitions') {
    view.append(pageHeading(title, description), dealSections(state.items.filter(item => item.ui_category === 'acquisitions')));
    return;
  }
  if (page === 'general') {
    view.append(pageHeading(title, description), storyList(state.items.filter(item => item.ui_category === 'general'),
      'No saved general news', state.latest_date ? 'The available daily digests have no general news items.'
        : 'Sector news appears here after a daily digest is saved.', 'h2'));
    return;
  }

  if (!state.watchlist.some(company => company.symbol === companyFilter)) companyFilter = '';
  const filter = element('div', 'filter');
  const label = element('label', '', 'Filter by company');
  const select = element('select');
  select.id = label.htmlFor = 'company-filter';
  select.add(new Option('All company news', ''));
  for (const company of state.watchlist) select.add(new Option(`${company.name} (${company.symbol})`, company.symbol));
  select.value = companyFilter;
  select.disabled = !state.watchlist.length;
  filter.append(label, select);
  const results = element('div');
  const update = () => {
    const stories = state.items.filter(item => item.ui_category === 'company'
      && (!companyFilter || item.company_symbols.includes(companyFilter)));
    const emptyDescription = companyFilter ? 'Newly added companies enter coverage on the next scheduled run.'
      : state.latest_date ? 'The available daily digests have no company news items.'
        : 'Company news appears here after a daily digest is saved.';
    results.replaceChildren(storyList(stories, companyFilter ? 'No saved news for this company' : 'No saved company news',
      emptyDescription, 'h2'));
  };
  select.addEventListener('change', () => {
    companyFilter = select.value;
    update();
  });
  update();
  view.append(pageHeading(title, description, filter), results);
}

function showFeedback(node, message, tone = 'success') {
  node.dataset.tone = tone;
  node.textContent = message;
}

function setWriteControls() {
  const busy = editingWatchlist || stateLoading;
  for (const control of view.querySelectorAll('[data-watchlist-write]')) control.disabled = busy;
}

async function editWatchlist(method, payload) {
  editingWatchlist = true;
  setWriteControls();
  try {
    const saved = await requestJSON('/api/watchlist', {
      method,
      headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': state.csrf_token },
      body: JSON.stringify(payload),
    });
    state.watchlist = saved.watchlist;
    try {
      state = await requestJSON('/api/state');
      stateError = '';
    } catch (error) {
      // The server already saved the watchlist. Keep the returned list and offer a refresh.
      stateError = error.message;
    }
    portfolioNotice = method === 'POST'
      ? { method, text: 'Company added. Coverage begins on the next scheduled run.' }
      : { method, text: 'Company removed.' };
  } catch (error) {
    if (error.status === 403) {
      stateError = 'Refresh dashboard data and try saving again.';
      throw new Error(stateError);
    }
    throw error;
  } finally {
    editingWatchlist = false;
    setWriteControls();
    renderRefreshNotice();
  }
}

function writeButton(node) {
  node.dataset.watchlistWrite = '';
  node.disabled = editingWatchlist || stateLoading;
  return node;
}

function watchCard(company, signal) {
  const card = element('article', 'watch-card');
  const open = link(companyPath(company.symbol), '', 'watch-card-link');
  const top = element('div', 'watch-card-top');
  const arrow = element('span', 'watch-arrow', '↗');
  arrow.setAttribute('aria-hidden', 'true');
  top.append(element('span', 'ticker', company.symbol), arrow);
  open.append(top, element('h3', '', company.name));
  const actions = element('div', 'watch-actions');
  const remove = writeButton(button('Remove', 'button button-text button-danger', () => {
    const prompt = element('div');
    prompt.append(element('p', 'remove-prompt', `Remove ${company.name}?`));
    const controls = element('div', 'inline-actions');
    const feedback = element('p', 'form-feedback');
    feedback.setAttribute('role', 'alert');
    const confirm = writeButton(button('Remove company', 'button button-danger', async () => {
      if (editingWatchlist || stateLoading) return;
      showFeedback(feedback, 'Removing company…');
      try {
        await editWatchlist('DELETE', { symbol: company.symbol });
        renderAfterWatchlistEdit(signal, 'watchlist-heading');
      } catch (error) {
        showFeedback(feedback, error.message, 'error');
        if (!signal.aborted) confirm.focus();
      }
    }));
    const cancel = writeButton(button('Cancel', 'button', () => {
      actions.replaceChildren(remove);
      remove.focus();
    }));
    controls.append(confirm, cancel);
    prompt.append(controls, feedback);
    actions.replaceChildren(prompt);
    cancel.focus();
  }));
  remove.setAttribute('aria-label', `Remove ${company.name}`);
  actions.append(remove);
  card.append(open, actions);
  return card;
}

function formField(id, label, input, hint = '') {
  const field = element('div', 'field');
  const caption = element('label', '', label);
  caption.htmlFor = input.id = id;
  field.append(caption, input);
  if (hint) {
    const tip = element('p', 'field-tip', hint);
    tip.id = id + '-hint';
    input.setAttribute('aria-describedby', tip.id);
    field.append(tip);
  }
  return field;
}

function addCompanyForm(signal) {
  const form = element('form', 'watch-form');
  const heading = element('h2', 'section-title', 'Add a company');
  const name = element('input');
  name.required = true;
  name.maxLength = 120;
  const symbol = element('input');
  symbol.required = true;
  symbol.maxLength = 38;
  symbol.spellcheck = false;
  symbol.autocapitalize = 'characters';
  symbol.autocomplete = 'off';
  symbol.placeholder = 'NYSE:GE';
  const aliases = element('textarea');
  aliases.rows = 3;
  aliases.maxLength = 1210;
  const feedback = element('p', 'form-feedback');
  feedback.setAttribute('role', 'status');
  if (portfolioNotice?.method === 'POST') showFeedback(feedback, portfolioNotice.text);
  const submit = writeButton(button('Add to portfolio', 'button button-primary'));
  submit.type = 'submit';
  form.append(heading, formField('company-name', 'Company name', name),
    formField('company-symbol', 'Exchange-qualified ticker', symbol, 'Include the exchange, as in NYSE:GE or NASDAQ:KTOS.'),
    formField('company-aliases', 'Aliases (optional)', aliases, 'Enter one alternative company name per line, up to 10.'),
    submit, feedback);

  form.addEventListener('input', event => {
    event.target.removeAttribute('aria-invalid');
    if (!editingWatchlist) showFeedback(feedback, '');
  });
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (editingWatchlist || stateLoading) return;
    const entry = { name: name.value.trim(), symbol: normalizeSymbol(symbol.value),
      aliases: aliases.value.split('\n').map(alias => alias.trim()).filter(Boolean) };
    if (!entry.symbol) {
      showFeedback(feedback, 'Use an exchange-qualified ticker such as NYSE:GE.', 'error');
      symbol.setAttribute('aria-invalid', 'true');
      symbol.focus();
      return;
    }
    showFeedback(feedback, 'Saving company…');
    try {
      await editWatchlist('POST', entry);
      renderAfterWatchlistEdit(signal, 'company-name');
    } catch (error) {
      showFeedback(feedback, error.message, 'error');
      if (!signal.aborted) submit.focus();
    }
  });
  return form;
}

function renderAfterWatchlistEdit(signal, focusId) {
  const shouldFocus = !signal.aborted;
  renderRoute();
  if (shouldFocus) document.getElementById(focusId)?.focus({ preventScroll: true });
}

function renderPortfolio(signal) {
  view.append(pageHeading(...pages.portfolio));
  const layout = element('div', 'portfolio-layout');
  const list = element('section');
  const heading = sectionHeading('Watchlist');
  heading.firstElementChild.id = 'watchlist-heading';
  heading.firstElementChild.tabIndex = -1;
  list.append(heading);
  if (portfolioNotice?.method === 'DELETE') {
    const feedback = element('p', 'form-feedback watch-list-feedback', portfolioNotice.text);
    feedback.setAttribute('role', 'status');
    list.append(feedback);
  }
  if (state.watchlist.length) {
    const grid = element('div', 'watch-grid');
    for (const company of state.watchlist) grid.append(watchCard(company, signal));
    list.append(grid);
  } else {
    list.append(statePanel('Your watchlist is empty', 'Add a company to include it in the next scheduled run.'));
  }
  layout.append(list, addCompanyForm(signal));
  view.append(layout);
}

function marketArticles(title, articles) {
  const section = element('section');
  section.append(sectionHeading(title));
  const grid = element('div', 'news-grid');
  for (const article of articles) {
    const card = element('article', 'story');
    const heading = element('h3', 'story-title');
    const [source] = storySources([article.url]);
    heading.append(source ? externalLink(source.href, article.title) : article.title);
    card.append(heading, element('p', 'story-dates', article.source));
    const published = new Date(article.published_at);
    if (article.published_at && !Number.isNaN(published.getTime())) {
      const time = element('time', 'story-dates', generationFormat.format(published));
      time.dateTime = article.published_at;
      card.append(time);
    }
    if (article.excerpt) card.append(element('p', 'story-summary', article.excerpt));
    grid.append(card);
  }
  section.append(grid);
  return section;
}

async function renderMarketOverview(signal) {
  view.append(pageHeading('Market Overview',
    'TradingView index levels and changes from the previous close. Quotes may be delayed.'));
  const quotes = element('div', 'market-index-grid');
  const news = element('div', 'stack');
  const loading = statePanel('Loading market reporting…', '', { loading: true });
  news.append(loading);
  view.append(quotes, news);
  for (const [, title, symbol] of marketIndices) {
    const quote = marketPanel('quote', symbol, title);
    quotes.append(quote.panel);
    mountMarketWidget(quote, symbol, signal);
  }
  try {
    const data = await requestJSON('/api/market-news', { signal });
    if (signal.aborted) return;
    news.replaceChildren(sectionHeading('What’s moving markets',
      'Published reporting from the past 48 hours. Article timing can differ from quote timing.'));
    if (data.unavailable) {
      news.append(statePanel('Market reporting unavailable', 'The news feeds did not respond.', { error: true }));
      return;
    }
    if (data.failed_feeds.length) {
      news.append(statePanel('Some news feeds are unavailable', data.failed_feeds.join(', ')));
    }
    let hasCoverage = false;
    for (const [key, title] of marketIndices) {
      if (!data.groups[key].length) continue;
      news.append(marketArticles(title, data.groups[key]));
      hasCoverage = true;
    }
    if (data.context.length) news.append(marketArticles('Broader market coverage', data.context));
    if (!hasCoverage) news.append(statePanel('No index-specific drivers reported',
      'No recent feed article directly tied one of these index moves to a driver.'));
  } catch {
    if (!signal.aborted) loading.replaceWith(statePanel(
      'Market reporting unavailable', 'Reload this tab to try the news feeds again.', { error: true }));
  }
}

function marketPanel(kind, symbol, title) {
  const definition = title ? { ...widgets[kind], label: title } : widgets[kind];
  const url = 'https://www.tradingview.com/symbols/' + symbol.replace(':', '-') + '/'
    + (kind === 'financials' ? 'financials-overview/' : '');
  const panel = element('section', 'widget-panel widget-' + kind);
  const heading = element('header', 'widget-panel-head');
  const providerLink = kind === 'financials' ? 'View financials on TradingView ↗' : 'View symbol on TradingView ↗';
  heading.append(element('h2', 'section-title', definition.label), externalLink(url, providerLink, 'widget-provider'));
  const status = element('p', 'widget-state', 'Loading TradingView data…');
  status.setAttribute('role', 'status');
  const widget = element('div', 'tradingview-widget-container');
  widget.id = `tradingview-${kind}-${++widgetId}`;
  const slot = element('div', 'tradingview-widget-container__widget');
  const credit = element('div', 'tradingview-widget-copyright');
  credit.append(externalLink(url, definition.label), ' by TradingView');
  widget.append(slot, credit);
  panel.append(heading, status, widget);
  return { panel, status, widget, definition };
}

function mountMarketWidget({ panel, status, widget, definition }, symbol, signal) {
  const unavailable = message => {
    panel.dataset.unavailable = '';
    status.dataset.tone = 'error';
    status.hidden = false;
    status.textContent = message;
  };
  const offlineMessage = 'TradingView data is unavailable while offline.';
  if (!navigator.onLine) {
    unavailable(offlineMessage);
    return;
  }

  const script = element('script');
  script.src = widgetBase + definition.script;
  script.async = true;
  script.textContent = JSON.stringify({ ...definition.settings, symbol, locale: 'en' });
  const loadError = 'This TradingView widget could not load. Use the link above to check available data.';
  let timeout;
  const stopWatching = () => {
    observer.disconnect();
    clearTimeout(timeout);
  };
  const fail = message => {
    stopWatching();
    script.remove();
    unavailable(message);
  };
  const observer = new MutationObserver(() => {
    const frame = widget.querySelector('iframe');
    if (!frame) return;
    observer.disconnect();
    frame.title = `${definition.label} for ${symbol} by TradingView`;
    frame.addEventListener('load', () => {
      clearTimeout(timeout);
      if (!panel.hasAttribute('data-unavailable')) status.hidden = true;
    }, { once: true, signal });
    frame.addEventListener('error', () => fail(loadError), { once: true, signal });
  });
  signal.addEventListener('abort', stopWatching, { once: true });
  window.addEventListener('offline', () => fail(offlineMessage), { once: true, signal });
  script.addEventListener('error', () => fail(loadError), { once: true, signal });
  observer.observe(widget, { childList: true, subtree: true });
  timeout = setTimeout(() => fail(loadError), 15000);
  widget.append(script);
}

function companySelector(symbol) {
  if (state.watchlist.length < 2) return null;
  const wrapper = element('div', 'filter');
  const label = element('label', '', 'Switch company');
  const select = element('select');
  select.id = label.htmlFor = 'company-switcher';
  for (const company of state.watchlist) select.add(new Option(company.name, company.symbol));
  select.value = symbol;
  select.addEventListener('change', () => { location.hash = companyPath(select.value); });
  wrapper.append(label, select);
  return wrapper;
}

async function renderCompany(symbol, signal, focus) {
  const back = link('#/portfolio', '← Back to portfolio', 'back-link');
  const loadingHeading = pageHeading('Company profile');
  const loading = statePanel('Loading company…', '', { loading: true });
  view.append(back, loadingHeading);
  if (!symbol) {
    view.append(statePanel('Company unavailable', 'Open a saved company from the portfolio.', { error: true }));
    return;
  }
  view.append(loading);
  try {
    const data = await requestJSON('/api/company?' + new URLSearchParams({ symbol }), { signal });
    if (signal.aborted) return;
    const { company, news, acquisitions } = data;
    if (company.symbol !== symbol || !normalizeSymbol(company.symbol)) throw new Error('The saved company symbol is invalid.');
    const heading = pageHeading(company.name, '', companySelector(symbol));
    heading.classList.add('company-heading');
    heading.firstElementChild.append(element('span', 'ticker', symbol));
    document.title = `${company.name} · Market Briefing`;

    const quote = marketPanel('quote', symbol);
    const chart = marketPanel('chart', symbol);
    const financials = marketPanel('financials', symbol);
    const market = element('div');
    const note = element('p', 'market-note', 'Availability and timing vary by exchange and symbol. If a widget has no data, use its TradingView link to check coverage.');
    const marketLayout = element('div', 'market-layout');
    marketLayout.append(chart.panel, financials.panel);
    market.append(note, quote.panel, marketLayout);

    const updates = element('div', 'stack');
    const companyNews = element('section');
    companyNews.append(sectionHeading('Company news'), storyList(news, 'No saved company news',
      'Newly added companies enter coverage on the next scheduled run.'));
    const companyDeals = element('section');
    companyDeals.append(sectionHeading('Related acquisitions'), storyList(acquisitions,
      'No saved acquisition updates', 'Deal coverage appears here when a saved digest links an acquisition to this company.'));
    updates.append(market, companyNews, companyDeals);
    view.replaceChildren(back, heading, updates);
    for (const widget of [quote, chart, financials]) mountMarketWidget(widget, symbol, signal);
    if (focus && (document.activeElement === loadingHeading.firstElementChild || document.activeElement === document.body)) {
      heading.querySelector('h1').focus({ preventScroll: true });
    }
  } catch (error) {
    if (signal.aborted) return;
    const retry = error.status === 404 ? null : button('Retry', 'button', () => renderRoute());
    loading.replaceWith(statePanel('Company unavailable', error.message, { error: true, action: retry }));
  }
}

function renderRoute(focus = false) {
  routeController?.abort();
  routeController = new AbortController();
  const { signal } = routeController;
  const { page, symbol } = currentRoute();
  document.title = Object.hasOwn(pages, page) ? `${pages[page][0]} · Market Briefing` : 'Market Briefing';
  for (const anchor of navLinks) {
    if (anchor.hash === '#/' + page) anchor.setAttribute('aria-current', 'page');
    else if (page === 'company' && anchor.hash === '#/portfolio') anchor.setAttribute('aria-current', 'location');
    else anchor.removeAttribute('aria-current');
  }
  renderEdition();
  renderRefreshNotice();
  view.replaceChildren();
  if (page === 'missing') {
    view.append(pageHeading('Page unavailable'), statePanel('Choose a dashboard tab', '',
      { action: link('#/general', 'Go to General News', 'button') }));
  } else if (page === 'market-overview') {
    renderMarketOverview(signal);
  } else if (page === 'saved-stories') {
    renderSavedStories();
  } else if (!state) {
    view.append(pageHeading(pages[page]?.[0] || 'Company profile'));
    view.append(stateError ? statePanel('Dashboard unavailable', stateError,
      { error: true, action: button('Retry', 'button', loadState) })
      : statePanel('Loading dashboard…', '', { loading: true }));
  } else if (page === 'company') {
    renderCompany(symbol, signal, focus);
  } else if (page === 'weekly-recap') {
    renderWeeklyRecap();
  } else if (page === 'portfolio') {
    renderPortfolio(signal);
  } else {
    renderNews(page);
  }
  if (focus) {
    view.querySelector('h1')?.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }
}

document.querySelector('.skip-link').addEventListener('click', event => {
  event.preventDefault();
  main.focus();
});
window.addEventListener('hashchange', () => renderRoute(true));
window.addEventListener('online', () => {
  if (currentRoute().page === 'company') renderRoute();
});
loadState();

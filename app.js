import { DEFAULT_WEIGHTS, rankAreas } from './ranking.mjs?v=20261213-reviews';
import { renderMap } from './map.js';

const byId = id => document.getElementById(id);
const dataVersion = new URL(import.meta.url).search;
const reviewDateFormat = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeZone: 'UTC' });
const cache = new Map();
const state = { bundle: null, radius: null, scores: [], shortlist: [], selectedId: null, weights: DEFAULT_WEIGHTS };
let loadVersion = 0;

function status(message, error = false) {
  byId('status').textContent = message;
  byId('status').classList.toggle('error', error);
}

async function readJson(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error('Could not load the saved map data. Please try again.');
  return response.json();
}

function districtData(slug) {
  if (!cache.has(slug)) {
    cache.set(slug, readJson(`./data/${encodeURIComponent(slug)}.json${dataVersion}`).catch(error => {
      cache.delete(slug);
      throw error;
    }));
  }
  return cache.get(slug);
}

function nameFor(area) {
  return area.landmark && area.landmark !== 'Area 0' ? area.landmark : `Area ${area.rank}`;
}

function number(value, suffix = '') {
  return value == null ? 'No data' : `${Math.round(value).toLocaleString('en-US')}${suffix}`;
}

function counted(count, unit) {
  return `${number(count)} ${unit}${count === 1 ? '' : 's'}`;
}

function reviewContext(bundle, radius, scoreMode, reviewWeight) {
  const evidence = bundle.reviewEvidence?.[radius];
  let message;
  if (scoreMode === 'sentiment_supported') {
    message = 'Review-supported scores use a shared review weight across this analysis.';
  } else if (evidence?.supportedBranches && reviewWeight === 0) {
    message = 'Map-only scores. Linked reviews meet the scoring threshold, and the review priority is zero.';
  } else if (evidence?.reviews) {
    message = 'Map-only scores. Each venue has fewer than five independent review groups.';
  } else if (evidence) {
    message = 'Map-only scores. No linked reviews in these search areas.';
  } else {
    message = 'Map-only scores. Review coverage is unavailable in this saved district data.';
  }
  byId('review-context').textContent = message;

  const summary = byId('review-summary');
  summary.hidden = !evidence?.reviews;
  if (evidence?.reviews) {
    summary.textContent = `${counted(evidence.reviews, 'linked review group')} across ${counted(evidence.branches, 'venue')}. ${counted(evidence.supportedBranches, 'venue')} ${evidence.supportedBranches === 1 ? 'meets' : 'meet'} the scoring threshold.`;
  }

  const period = byId('review-period');
  const start = new Date(bundle.reviewPeriod?.start);
  const end = new Date(bundle.reviewPeriod?.end);
  period.hidden = !evidence?.reviews || !Number.isFinite(start.getTime()) || !Number.isFinite(end.getTime()) || start > end;
  if (!period.hidden) period.textContent = `Historical review posting window ${reviewDateFormat.formatRange(start, end)}. Individual visit dates are unavailable.`;
}

function areaReviewCoverage(area) {
  if (area.sentiment_status === 'available' && Number.isFinite(area.nearby_negative_sentiment)) {
    const negativeShare = area.nearby_negative_sentiment.toLocaleString('en-US', { style: 'percent' });
    return `Local negative sentiment estimate ${negativeShare}, based on ${counted(area.supported_review_count, 'independent review group')} across ${counted(area.supported_cafe_count, 'venue')}.`;
  }
  if (area.sentiment_status === 'insufficient') {
    return `Limited review coverage. ${counted(area.nearby_independent_review_count, 'linked review group')} nearby. A venue needs five independent review groups for scoring.`;
  }
  if (area.sentiment_status === 'missing') return 'No linked review evidence for this search area.';
  return 'Review coverage is unavailable in this saved district data.';
}

function nearbyCafes(area) {
  const container = byId('nearby-cafes');
  const cafes = area.nearby_cafe_name_distance_json ?? [];
  if (!cafes.length) {
    container.textContent = 'No cafés are recorded on the map within this search radius.';
    return;
  }
  const showTypes = cafes.some(cafe => cafe.venue_type);
  const table = document.createElement('table');
  const heading = table.createTHead().insertRow();
  for (const label of showTypes ? ['Café', 'Distance', 'Type'] : ['Café', 'Distance']) {
    const cell = document.createElement('th');
    cell.scope = 'col';
    cell.textContent = label;
    heading.append(cell);
  }
  const body = table.createTBody();
  for (const cafe of cafes) {
    const row = body.insertRow();
    row.insertCell().textContent = cafe.name || 'Unnamed café';
    row.insertCell().textContent = number(cafe.distance_m, ' m');
    if (showTypes) row.insertCell().textContent = cafe.venue_type || 'Mapped café';
  }
  const tableScroll = document.createElement('div');
  tableScroll.className = 'table-scroll';
  tableScroll.append(table);
  container.replaceChildren(tableScroll);
  if (showTypes) {
    const note = document.createElement('p');
    note.className = 'secondary';
    note.textContent = 'Restaurant entries have separately documented coffee service and retain their OpenStreetMap tags.';
    container.append(note);
  }
}

function listAreas() {
  const list = byId('area-list');
  const position = list.scrollTop;
  const cards = state.shortlist.map(area => {
    const card = document.createElement('button');
    card.type = 'button';
    card.className = 'area-card';
    card.setAttribute('role', 'radio');
    card.setAttribute('aria-checked', String(area.candidate_id === state.selectedId));
    card.tabIndex = area.candidate_id === state.selectedId ? 0 : -1;
    const title = document.createElement('strong');
    title.textContent = `${area.rank}. ${nameFor(area)}`;
    const description = document.createElement('span');
    const cafes = area.nearby_cafes_at_competition_radius;
    description.textContent = `${area.final_location_score.toFixed(1)}/100 · ${cafes == null ? 'Café data unavailable' : `${cafes} café${cafes === 1 ? '' : 's'} nearby`}`;
    card.append(title, description);
    card.addEventListener('click', () => selectArea(area.candidate_id, true));
    card.addEventListener('keydown', event => {
      const directions = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 };
      if (!(event.key in directions)) return;
      event.preventDefault();
      const index = state.shortlist.findIndex(row => row.candidate_id === area.candidate_id);
      const next = (index + directions[event.key] + state.shortlist.length) % state.shortlist.length;
      selectArea(state.shortlist[next].candidate_id, true);
    });
    return card;
  });
  list.replaceChildren(...cards);
  list.scrollTop = position;
}

function details() {
  const area = state.shortlist.find(row => row.candidate_id === state.selectedId);
  if (!area) return;
  byId('area-title').textContent = `Area ${area.rank}`;
  byId('area-landmark').textContent = `${nameFor(area)} · ${state.bundle.name}`;
  byId('area-score').textContent = `${area.final_location_score.toFixed(1)}/100`;
  byId('nearest-cafe').textContent = number(area.nearest_cafe_distance_m, ' m');
  byId('nearest-metro').textContent = number(area.nearest_metro_distance_m, ' m');
  byId('offices-nearby').textContent = number(area.nearby_offices);
  byId('area-map-link').href = area.osm_map_url;
  byId('area-explanation').textContent = area.sentiment_explanation ?? area.explanation;
  byId('data-details').textContent = `Map data ${state.bundle.sourceDate}. Input availability ${Math.round(area.geographic_coverage * 100)}%. Coordinates ${area.latitude.toFixed(5)}, ${area.longitude.toFixed(5)}. Distances are measured in a straight line.`;
  byId('area-review-coverage').textContent = areaReviewCoverage(area);
  const reviewComparison = byId('review-comparison');
  reviewComparison.hidden = area.score_mode !== 'sentiment_supported';
  if (!reviewComparison.hidden) {
    byId('map-only-score').textContent = `${area.geography_only_score.toFixed(1)}/100`;
    byId('review-score-points').textContent = `${area.direct_review_contribution.toFixed(2)} points`;
  }
  const factors = [
    ['Walking paths', 'pedestrian_activity_score'], ['Less competition', 'competition_score'],
    ['Public transport', 'accessibility_score'], ['Nearby activity', 'facilities_score'],
  ];
  if (!reviewComparison.hidden) factors.push(['Customer review opportunity', 'market_gap_score']);
  byId('factor-bars').replaceChildren(...factors.map(([label, field]) => {
    const row = document.createElement('div');
    row.className = 'factor-row';
    const heading = document.createElement('div');
    heading.className = 'factor-label';
    const score = area[field];
    heading.textContent = `${label} · ${score == null ? 'No data' : `${score.toFixed(1)}/100`}`;
    row.append(heading);
    if (score != null) {
      const bar = document.createElement('progress');
      bar.max = 100;
      bar.value = score;
      bar.setAttribute('aria-label', label);
      row.append(bar);
    }
    return row;
  }));
  nearbyCafes(area);
}

function selectedLayers() {
  return new Set([...document.querySelectorAll('[data-layer]:checked')].map(input => input.dataset.layer));
}

async function map() {
  if (!state.bundle) return;
  await renderMap(byId('map'), state.bundle, state.scores, state.shortlist, state.selectedId, selectedLayers(), id => selectArea(id));
}

async function selectArea(id, focus = false) {
  if (!state.shortlist.some(area => area.candidate_id === id)) return;
  state.selectedId = id;
  listAreas();
  details();
  if (focus) byId('area-list').querySelector('[aria-checked="true"]')?.focus({ preventScroll: true });
  try { await map(); } catch { status('The map could not redraw. The area details are still available.', true); }
}

function readWeights() {
  const inputs = [...document.querySelectorAll('[data-weight]')];
  const weights = Object.fromEntries(inputs.map(input => [input.dataset.weight, input.valueAsNumber]));
  const valid = Object.values(weights).every(value => Number.isFinite(value) && value >= 0 && value <= 100);
  const geographicWeight = weights.pedestrian + weights.competition + weights.accessibility + weights.facilities;
  if (valid && geographicWeight > 0) return weights;
  for (const input of inputs) input.value = state.weights[input.dataset.weight];
  const message = valid ? 'Give at least one map factor a priority above zero.' : 'Enter a priority between 0 and 100 for each factor.';
  status(`${message} The previous priorities have been restored.`, true);
  return null;
}

async function update() {
  const weights = readWeights();
  if (!weights) return;
  const version = ++loadVersion;
  const district = byId('district').value;
  const radius = byId('radius').value;
  const count = Number(byId('count').value);
  byId('count-value').textContent = count;
  byId('download').disabled = true;
  byId('map').setAttribute('aria-busy', 'true');
  status('Loading saved district data…');
  try {
    const bundle = await districtData(district);
    if (version !== loadVersion) return;
    const { scores, shortlist } = rankAreas(bundle.scenarios[radius], weights, count);
    if (!shortlist.length) throw new Error('No eligible areas were found for these settings.');
    const changedDistrict = state.bundle?.district !== district;
    Object.assign(state, { bundle, radius, scores, shortlist, weights });
    if (!shortlist.some(area => area.candidate_id === state.selectedId)) state.selectedId = shortlist[0].candidate_id;
    byId('areas-checked').textContent = scores.length.toLocaleString('en-US');
    byId('recommended-count').textContent = shortlist.length;
    byId('district-context').textContent = bundle.name;
    byId('radius-context').textContent = `${radius === '1000' ? '1 km' : `${radius} m`} café search radius`;
    reviewContext(bundle, radius, shortlist[0].score_mode, weights.market_gap);
    listAreas();
    if (changedDistrict) byId('area-list').scrollTop = 0;
    details();
    await map();
    if (version !== loadVersion) return;
    byId('download').disabled = false;
    status('');
  } catch (error) {
    if (version === loadVersion) status(error.message || 'Could not load this district. Please try again.', true);
  } finally {
    if (version === loadVersion) byId('map').setAttribute('aria-busy', 'false');
  }
}

function csvCell(value) {
  let text = value == null ? '' : String(value);
  if (/^\s*[=+\-@]/.test(text)) text = `'${text}`;
  return `"${text.replaceAll('"', '""')}"`;
}

function download() {
  if (!state.shortlist.length) return;
  const fields = ['rank', 'candidate_id', 'district', 'latitude', 'longitude', 'final_location_score',
    'competition_radius_m', 'nearby_cafes_at_competition_radius', 'nearest_cafe_distance_m', 'nearby_offices',
    'nearby_universities', 'nearby_transport_stops', 'nearest_metro_distance_m', 'score_mode', 'explanation', 'osm_map_url',
    'geography_only_score', 'direct_review_contribution', 'market_gap_score', 'sentiment_status',
    'nearby_independent_review_count', 'supported_review_count', 'supported_cafe_count', 'nearby_negative_sentiment'];
  const lines = [fields.join(','), ...state.shortlist.map(area => {
    const row = { ...area, explanation: area.sentiment_explanation ?? area.explanation };
    return fields.map(field => csvCell(row[field])).join(',');
  })];
  const url = URL.createObjectURL(new Blob(['\ufeff', lines.join('\r\n')], { type: 'text/csv;charset=utf-8' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = `coffeespot-${state.bundle.district}-${state.radius}m.csv`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function showPage(page) {
  const name = ['locations', 'methodology', 'models'].includes(page) ? page : 'locations';
  for (const section of document.querySelectorAll('[id^="page-"]')) section.hidden = section.id !== `page-${name}`;
  for (const link of document.querySelectorAll('[data-page]')) {
    if (link.dataset.page === name) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  }
  if (name === 'locations' && state.bundle) {
    requestAnimationFrame(() => window.Plotly?.Plots.resize(byId('map')).catch(() => {}));
  }
}

async function start() {
  const catalog = await readJson(`./data/districts.json${dataVersion}`);
  byId('district').replaceChildren(...catalog.districts.map(district => {
    const option = document.createElement('option');
    option.value = district.slug;
    option.textContent = district.name;
    return option;
  }));
  byId('district').value = catalog.defaultDistrict;
  byId('district').addEventListener('change', update);
  byId('radius').addEventListener('change', update);
  byId('count').addEventListener('input', update);
  for (const input of document.querySelectorAll('[data-weight]')) input.addEventListener('change', update);
  for (const input of document.querySelectorAll('[data-layer]')) input.addEventListener('change', () => map().catch(() => status('The map could not redraw. Please reload this page.', true)));
  byId('download').addEventListener('click', download);
  for (const link of document.querySelectorAll('[data-page]')) {
    link.addEventListener('click', event => {
      event.preventDefault();
      location.hash = link.dataset.page;
      showPage(link.dataset.page);
    });
  }
  addEventListener('hashchange', () => showPage(location.hash.slice(1)));
  showPage(location.hash.slice(1));
  await update();
}

start().catch(error => status(error.message || 'The site could not load. Please reload the page.', true));

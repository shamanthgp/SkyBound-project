// SkyBound SPA Coordinator — Zero-dependency ES module

import { apiRequest, ApiError } from './api.js';
import { buildGoogleCalendarUrl, downloadBookingIcs } from './calendar.js';
import {
  airportCode,
  attachDialogLightDismissFallback,
  cityName,
  confirmAction,
  formatINR,
  getLocalYMD,
  h,
  initAriaInvalidSync,
  showToast,
  svgIcon,
} from './dom.js';

const CLASS_MULTIPLIERS = { Economy: 1.0, Premium: 1.2, Business: 2.0 };
const CLASS_TAGS = { Economy: 'Budget Pick', Premium: 'Best Value', Business: 'Executive' };

const state = {
  view: 'search-view',
  airports: [],
  deals: [],
  search: {
    tripType: 'round',
    origin: 'Delhi (DEL)',
    dest: 'Mumbai (BOM)',
    depDate: getLocalYMD(),
    retDate: '',
    passengers: 1,
    cabinClass: 'Premium',
  },
  flights: [],
  availableAirlines: [],
  selectedFlight: null,
  selectedClass: 'Premium',
  selectedSeats: [],
  lastBookings: [],
  bookings: [],
  alerts: [],
  user: null,
  token: null,
  authTab: 'login',
  signupPendingEmail: '',
  pendingBookingRedirect: false,
  notifications: [
    {
      title: 'Welcome to SkyBound v2',
      body: 'Live seat maps, server-verified fares, and dark mode are enabled.',
      time: 'Just now',
    },
  ],
};

// =========================================================================
// Theme Toggle (persisted override; defaults to system prefers-color-scheme)
// =========================================================================
function applyColorScheme(theme) {
  const meta = document.querySelector('meta[name="color-scheme"]');
  if (theme === 'light' || theme === 'dark') {
    document.documentElement.dataset.theme = theme;
    if (meta) meta.setAttribute('content', theme);
  } else {
    delete document.documentElement.dataset.theme;
    if (meta) meta.setAttribute('content', 'light dark');
  }
}

function initTheme() {
  const saved = localStorage.getItem('skybound_theme');
  applyColorScheme(saved);
  updateThemeIcon();

  document.getElementById('theme-toggle')?.addEventListener('click', () => {
    const isDark = isCurrentlyDark();
    const next = isDark ? 'light' : 'dark';
    applyColorScheme(next);
    localStorage.setItem('skybound_theme', next);
    updateThemeIcon();
  });

  const mq = window.matchMedia('(prefers-color-scheme: dark)');
  mq.addEventListener('change', () => {
    if (!localStorage.getItem('skybound_theme')) updateThemeIcon();
  });
}

function isCurrentlyDark() {
  const explicit = document.documentElement.dataset.theme;
  if (explicit === 'dark') return true;
  if (explicit === 'light') return false;
  return window.matchMedia('(prefers-color-scheme: dark)').matches;
}

function updateThemeIcon() {
  const dark = isCurrentlyDark();
  const sun = document.getElementById('theme-icon-sun');
  const moon = document.getElementById('theme-icon-moon');
  if (sun && moon) {
    sun.hidden = dark;
    moon.hidden = !dark;
  }
}

// =========================================================================
// View Transitions & History Routing
// =========================================================================
const VIEW_PATHS = {
  'search-view': '/',
  'results-view': '/results',
  'details-view': '/flight',
  'booking-view': '/book',
  'success-view': '/confirmation',
  'dashboard-view': '/dashboard',
};

const VIEW_HEADINGS = {
  'search-view': 'search-heading',
  'results-view': 'results-headline',
  'details-view': 'detail-route',
  'booking-view': 'booking-heading',
  'success-view': 'success-heading',
  'dashboard-view': 'dashboard-welcome',
};

function navigateTo(viewId, { pushState = true } = {}) {
  if (viewId === 'dashboard-view' && !state.user) {
    showToast('Please sign in to view your trips.', 'info');
    openAuthModal('login');
    return;
  }
  if (viewId === 'details-view' && !state.selectedFlight) {
    viewId = 'search-view';
  }
  if (viewId === 'booking-view' && !state.selectedFlight) {
    viewId = 'search-view';
  }

  const applyUpdate = () => {
    document.querySelectorAll('.view-panel').forEach((panel) => {
      panel.hidden = panel.id !== viewId;
    });
    state.view = viewId;

    document.querySelectorAll('.primary-nav .nav-link').forEach((btn) => {
      if (btn.dataset.nav === viewId) {
        btn.setAttribute('aria-current', 'page');
      } else {
        btn.removeAttribute('aria-current');
      }
    });

    if (pushState) {
      const targetPath =
        viewId === 'details-view' && state.selectedFlight
          ? `/flight/${encodeURIComponent(state.selectedFlight.id)}`
          : VIEW_PATHS[viewId] || '/';
      if (window.location.pathname !== targetPath) {
        history.pushState({ viewId }, '', targetPath);
      }
    }

    window.scrollTo({ top: 0, behavior: 'instant' });
  };

  const focusTarget = () => {
    const headingId = VIEW_HEADINGS[viewId];
    const panel = document.getElementById(viewId);
    const heading = headingId ? document.getElementById(headingId) : null;
    if (heading) {
      heading.setAttribute('tabindex', '-1');
      heading.focus({ preventScroll: true });
    } else {
      panel?.focus({ preventScroll: true });
    }
  };

  if (viewId === 'dashboard-view') {
    loadDashboardData();
  }

  if (document.startViewTransition && !window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    const transition = document.startViewTransition(applyUpdate);
    transition.finished.finally(focusTarget);
  } else {
    applyUpdate();
    focusTarget();
  }
}

// =========================================================================
// Notifications
// =========================================================================
function addNotification(title, body) {
  state.notifications.unshift({ title, body, time: 'Just now' });
  state.notifications = state.notifications.slice(0, 12);
  renderNotifications();
  const dot = document.getElementById('notification-dot');
  if (dot) dot.hidden = false;
}

function renderNotifications() {
  const list = document.getElementById('notification-list');
  if (!list) return;
  if (!state.notifications.length) {
    list.replaceChildren(
      h('div', { class: 'notif-item text-muted notif-empty' }, 'No new notifications.')
    );
    return;
  }
  const nodes = state.notifications.map((n) =>
    h(
      'div',
      { class: 'notif-item' },
      svgIcon('info', 'icon icon-sm'),
      h(
        'div',
        {},
        h('p', { class: 'notif-title' }, n.title),
        h('p', { class: 'notif-body' }, n.body),
        h('span', { class: 'notif-time' }, n.time)
      )
    )
  );
  list.replaceChildren(...nodes);
}

// =========================================================================
// Auth & Session Management
// =========================================================================
function updateAuthUI() {
  const nameEl = document.getElementById('username-display');
  const avatarEl = document.getElementById('avatar-initials');
  const menuEmail = document.getElementById('profile-menu-email');
  const drawerBtn = document.getElementById('drawer-auth-btn');

  if (state.user) {
    const firstName = state.user.name.split(/\s+/)[0];
    const initials = state.user.name
      .split(/\s+/)
      .slice(0, 2)
      .map((s) => s[0]?.toUpperCase() || '')
      .join('');
    if (nameEl) nameEl.textContent = firstName;
    if (avatarEl) avatarEl.replaceChildren(document.createTextNode(initials || 'U'));
    if (menuEmail) menuEmail.textContent = state.user.email;
    if (drawerBtn) drawerBtn.textContent = `Sign Out (${firstName})`;
  } else {
    if (nameEl) nameEl.textContent = 'Sign In';
    if (avatarEl) avatarEl.replaceChildren(svgIcon('user', 'icon icon-sm'));
    if (menuEmail) menuEmail.textContent = '';
    if (drawerBtn) drawerBtn.textContent = 'Sign In / Create Account';
  }
}

async function restoreSession() {
  const savedToken = localStorage.getItem('skybound_token');
  if (savedToken) state.token = savedToken;
  try {
    const session = await apiRequest('/api/session', { token: state.token });
    if (session && session.authenticated && session.user) {
      state.user = session.user;
      updateAuthUI();
    } else {
      state.user = null;
      state.token = null;
      localStorage.removeItem('skybound_token');
      updateAuthUI();
    }
  } catch {
    state.user = null;
    state.token = null;
    localStorage.removeItem('skybound_token');
    updateAuthUI();
  }
}

function openAuthModal(tab = 'login') {
  const modal = document.getElementById('auth-modal');
  if (!modal) return;
  document.getElementById('auth-form')?.reset();
  setAuthTab(tab);
  const banner = document.getElementById('auth-error-banner');
  if (banner) banner.hidden = true;

  const remember = localStorage.getItem('skybound_remember_me') === 'true';
  const emailInput = document.getElementById('auth-email');
  const passInput = document.getElementById('auth-password');
  const rememberCheck = document.getElementById('auth-remember');
  if (rememberCheck) rememberCheck.checked = remember;
  if (emailInput) {
    emailInput.value = remember ? localStorage.getItem('skybound_remembered_email') || '' : '';
  }
  if (passInput) passInput.value = '';
  if (!modal.open) modal.showModal();
}

function setAuthTab(tab) {
  state.authTab = tab;
  const isSignup = tab === 'signup';
  document.getElementById('tab-login').setAttribute('aria-selected', String(!isSignup));
  document.getElementById('tab-signup').setAttribute('aria-selected', String(isSignup));
  document.getElementById('auth-name-container').hidden = !isSignup;
  document.getElementById('auth-name').required = isSignup;
  document.getElementById('auth-password-hint').hidden = !isSignup;
  document.getElementById('auth-password').setAttribute('autocomplete', isSignup ? 'new-password' : 'current-password');
  const pw = document.getElementById('auth-password');
  if (isSignup) pw.setAttribute('minlength', '8'); else pw.removeAttribute('minlength');
  pw.removeAttribute('aria-invalid');
  if (pw.value === '') pw.setCustomValidity('');
  document.getElementById('remember-me-container').hidden = isSignup;
  document.getElementById('auth-submit-btn').textContent = isSignup ? 'Create Account' : 'Sign In';
  document.getElementById('auth-error-banner').hidden = true;
}

async function handleAuthSubmit(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const banner = document.getElementById('auth-error-banner');
  const submitBtn = document.getElementById('auth-submit-btn');
  banner.hidden = true;

  if (!form.checkValidity()) {
    form.reportValidity();
    return;
  }

  const email = document.getElementById('auth-email').value.trim();
  const password = document.getElementById('auth-password').value;
  submitBtn.disabled = true;

  try {
    if (state.authTab === 'signup') {
      const name = document.getElementById('auth-name').value.trim();
      const res = await apiRequest('/api/signup', {
        method: 'POST',
        body: { name, email, password },
      });
      state.signupPendingEmail = res.email;
      document.getElementById('auth-modal').close();
      openOtpModal(res);
      return;
    }

    const res = await apiRequest('/api/login', {
      method: 'POST',
      body: { email, password },
    });
    state.user = { name: res.name, email: res.email };
    state.token = res.token || null;
    if (state.token) localStorage.setItem('skybound_token', state.token);

    const remember = document.getElementById('auth-remember').checked;
    if (remember) {
      localStorage.setItem('skybound_remember_me', 'true');
      localStorage.setItem('skybound_remembered_email', email);
    } else {
      localStorage.removeItem('skybound_remember_me');
      localStorage.removeItem('skybound_remembered_email');
    }

    updateAuthUI();
    document.getElementById('auth-modal').close();
    showToast(`Welcome back, ${res.name.split(/\s+/)[0]}!`, 'success');
    addNotification('Signed in', `Active session for ${res.email}.`);

    if (state.pendingBookingRedirect) {
      state.pendingBookingRedirect = false;
      openBookingView();
    } else {
      navigateTo('dashboard-view');
    }
  } catch (err) {
    banner.textContent = err.message || 'Authentication failed.';
    banner.hidden = false;
  } finally {
    submitBtn.disabled = false;
  }
}

function openOtpModal(signupRes) {
  const modal = document.getElementById('otp-modal');
  document.getElementById('verification-email-target').textContent = signupRes.email;
  document.getElementById('otp-input').value = '';
  document.getElementById('otp-error-banner').hidden = true;

  const demoBox = document.getElementById('demo-otp-container');
  const demoVal = document.getElementById('demo-otp-value');
  if (signupRes.demoOtp) {
    demoVal.textContent = signupRes.demoOtp;
    demoBox.hidden = false;
  } else {
    demoBox.hidden = true;
    if (signupRes.emailed === false) {
      showToast('SMTP is not configured on this server; check server logs for the OTP.', 'info');
    }
  }
  modal.showModal();
}

async function handleOtpSubmit(event) {
  event.preventDefault();
  const otp = document.getElementById('otp-input').value.trim();
  const banner = document.getElementById('otp-error-banner');
  const btn = document.getElementById('otp-submit-btn');
  banner.hidden = true;

  if (!/^\d{6}$/.test(otp)) {
    banner.textContent = 'Enter a valid 6-digit numeric code.';
    banner.hidden = false;
    return;
  }

  btn.disabled = true;
  try {
    await apiRequest('/api/confirm', {
      method: 'POST',
      body: { email: state.signupPendingEmail, otp },
    });
    document.getElementById('otp-modal').close();
    showToast('Email verified! You can now sign in.', 'success');
    openAuthModal('login');
    document.getElementById('auth-email').value = state.signupPendingEmail;
    document.getElementById('auth-password').focus();
  } catch (err) {
    banner.textContent = err.message || 'Verification failed.';
    banner.hidden = false;
  } finally {
    btn.disabled = false;
  }
}

async function handleLogout() {
  try {
    await apiRequest('/api/logout', { method: 'POST', token: state.token });
  } catch {
    // Clear local state regardless
  }
  state.user = null;
  state.token = null;
  state.bookings = [];
  state.alerts = [];
  localStorage.removeItem('skybound_token');
  updateAuthUI();
  showToast('You have been signed out.', 'info');
  navigateTo('search-view');
}

// =========================================================================
// Airports Combobox & Deals
// =========================================================================
function initCombobox(inputId, listId) {
  const input = document.getElementById(inputId);
  const list = document.getElementById(listId);
  if (!input || !list) return;

  let activeIndex = -1;

  const closeList = () => {
    list.hidden = true;
    input.setAttribute('aria-expanded', 'false');
    activeIndex = -1;
  };

  const renderList = (query) => {
    const q = query.trim().toLowerCase();
    const matches = state.airports.filter(
      (a) =>
        !q ||
        a.label.toLowerCase().includes(q) ||
        a.name.toLowerCase().includes(q)
    );
    if (!matches.length) {
      list.replaceChildren(h('li', { class: 'autocomplete-option text-subtle' }, 'No matching airports'));
    } else {
      list.replaceChildren(
        ...matches.map((airport, idx) =>
          h(
            'li',
            {
              role: 'option',
              'aria-selected': String(idx === activeIndex),
              class: 'autocomplete-option',
              onmousedown: (e) => {
                e.preventDefault();
                input.value = airport.label;
                closeList();
              },
            },
            h('span', {}, airport.city),
            h('span', { class: 'autocomplete-code' }, airport.code)
          )
        )
      );
    }
    list.hidden = false;
    input.setAttribute('aria-expanded', 'true');
  };

  input.addEventListener('focus', () => renderList(''));
  input.addEventListener('input', () => {
    activeIndex = -1;
    renderList(input.value);
  });
  input.addEventListener('blur', () => setTimeout(closeList, 120));
  input.addEventListener('keydown', (e) => {
    const options = Array.from(list.querySelectorAll('[role="option"]'));
    if (e.key === 'ArrowDown' && options.length) {
      e.preventDefault();
      activeIndex = (activeIndex + 1) % options.length;
      options.forEach((opt, i) => opt.setAttribute('aria-selected', String(i === activeIndex)));
    } else if (e.key === 'ArrowUp' && options.length) {
      e.preventDefault();
      activeIndex = (activeIndex - 1 + options.length) % options.length;
      options.forEach((opt, i) => opt.setAttribute('aria-selected', String(i === activeIndex)));
    } else if (e.key === 'Enter' && !list.hidden && activeIndex >= 0 && options[activeIndex]) {
      e.preventDefault();
      options[activeIndex].dispatchEvent(new MouseEvent('mousedown', { bubbles: true }));
    } else if (e.key === 'Escape') {
      closeList();
    }
  });
}

async function loadInitialCatalog() {
  try {
    const [airports, deals] = await Promise.all([
      apiRequest('/api/airports'),
      apiRequest('/api/deals'),
    ]);
    state.airports = airports || [];
    state.deals = deals || [];
    renderDeals();
  } catch (err) {
    showToast('Could not load flight catalog from server.', 'error');
    console.error(err);
  }
}

function renderDeals() {
  const grid = document.getElementById('deals-grid');
  if (!grid) return;
  const cards = state.deals.map((deal) =>
    h(
      'article',
      { class: 'deal-card' },
      h(
        'div',
        { class: 'deal-media' },
        h('img', { src: deal.image, alt: `${deal.city}, ${deal.region}`, loading: 'lazy' }),
        h('span', { class: 'badge badge-dark deal-badge' }, deal.badge)
      ),
      h(
        'div',
        { class: 'deal-body' },
        h(
          'div',
          { class: 'deal-row' },
          h(
            'div',
            {},
            h('h3', { class: 'deal-city' }, deal.city),
            h('p', { class: 'deal-tagline' }, deal.tagline)
          ),
          h(
            'div',
            { class: 'deal-price' },
            h('p', { class: 'deal-strike' }, deal.originalPriceFormatted),
            h('p', { class: 'deal-amount' }, deal.priceFormatted),
            h('p', { class: 'deal-unit' }, 'incl. taxes')
          )
        ),
        h(
          'button',
          {
            type: 'button',
            class: 'btn btn-outline-brand btn-block',
            onclick: () => {
              document.getElementById('search-origin').value = deal.origin;
              document.getElementById('search-dest').value = deal.dest;
              runFlightSearch();
            },
          },
          `View flights to ${deal.city}`
        )
      )
    )
  );
  grid.replaceChildren(...cards);
}

// =========================================================================
// Flight Search, Filtering & Sorting (server-driven)
// =========================================================================
function setTripType(type) {
  state.search.tripType = type;
  const isRound = type === 'round';
  document.getElementById('trip-round').setAttribute('aria-pressed', String(isRound));
  document.getElementById('trip-oneway').setAttribute('aria-pressed', String(!isRound));
  document.getElementById('return-date-container').hidden = !isRound;
  document.getElementById('search-ret-date').required = isRound;
  document.getElementById('search-inputs-grid').classList.toggle('oneway', !isRound);
}

async function runFlightSearch() {
  const origin = document.getElementById('search-origin').value.trim();
  const dest = document.getElementById('search-dest').value.trim();
  const depDate = document.getElementById('search-dep-date').value;
  const retDate = document.getElementById('search-ret-date').value;
  const passengers = parseInt(document.getElementById('search-passengers').value, 10) || 1;
  const cabinClass = document.getElementById('search-class').value || 'Premium';

  const today = getLocalYMD();
  if (!depDate || depDate < today) {
    showToast('Departure date cannot be in the past.', 'error');
    return;
  }
  if (state.search.tripType === 'round' && (!retDate || retDate < depDate)) {
    showToast('Return date cannot be earlier than departure date.', 'error');
    return;
  }

  state.search = { ...state.search, origin, dest, depDate, retDate, passengers, cabinClass };
  await fetchAndRenderFlights({ resetSlider: true });
  navigateTo('results-view');
}

async function fetchAndRenderFlights({ resetSlider = false } = {}) {
  const slider = document.getElementById('filter-price-slider');
  const maxPrice = resetSlider ? null : parseInt(slider.value, 10);
  const minScore = document.getElementById('filter-max-amenities').checked ? 8.0 : null;
  const amenities = Array.from(document.querySelectorAll('.amenity-filter:checked')).map((c) => c.value);
  const airlineChecks = Array.from(document.querySelectorAll('.airline-filter'));
  const airlines =
    airlineChecks.length > 0 ? airlineChecks.filter((c) => c.checked).map((c) => c.value) : null;
  const sort = document.getElementById('sort-select').value || 'best';

  const params = new URLSearchParams({
    origin: state.search.origin,
    dest: state.search.dest,
    sort,
  });
  if (maxPrice !== null) params.set('maxPrice', String(maxPrice));
  if (minScore !== null) params.set('minScore', String(minScore));
  if (amenities.length) params.set('amenities', amenities.join(','));
  if (airlines !== null) params.set('airlines', airlines.join(','));

  const container = document.getElementById('flights-list-container');
  const countEl = document.getElementById('results-count');
  countEl.textContent = 'Searching flights...';

  try {
    const data = await apiRequest(`/api/flights?${params.toString()}`);
    state.flights = data.flights || [];
    state.search.origin = data.origin;
    state.search.dest = data.dest;

    document.getElementById('results-headline').textContent = `${cityName(data.origin)} to ${cityName(data.dest)}`;
    countEl.textContent = `${data.count} of ${data.totalAvailable} flight${data.totalAvailable === 1 ? '' : 's'} shown · ${state.search.depDate}`;

    if (resetSlider && data.priceBounds) {
      const maxBound = Math.max(15000, Math.ceil(data.priceBounds.max / 1000) * 1000);
      slider.max = String(maxBound);
      slider.value = String(maxBound);
      document.getElementById('slider-price-display').textContent = formatINR(maxBound);
    }

    if (resetSlider || state.availableAirlines.length === 0) {
      state.availableAirlines = data.airlines || [];
      renderAirlineFilters();
    }

    renderFlightsList(state.flights, container);
  } catch (err) {
    countEl.textContent = 'Could not load flights.';
    showToast(err.message || 'Search failed.', 'error');
  }
}

function renderAirlineFilters() {
  const host = document.getElementById('airline-filters-container');
  if (!host) return;
  host.replaceChildren(
    ...state.availableAirlines.map((airline) =>
      h(
        'label',
        { class: 'checkbox-row' },
        h('input', {
          type: 'checkbox',
          class: 'airline-filter',
          value: airline,
          checked: true,
          onchange: () => fetchAndRenderFlights(),
        }),
        h('span', {}, airline)
      )
    )
  );
}

function renderFlightsList(flights, container) {
  if (!flights.length) {
    container.replaceChildren(
      h(
        'div',
        { class: 'empty-state' },
        svgIcon('search', 'icon icon-xl text-subtle'),
        h('h3', {}, 'No matching flights'),
        h('p', {}, 'Try raising the max fare slider or clearing a few amenity filters.'),
        h('button', { type: 'button', class: 'btn btn-secondary btn-sm', onclick: resetFilters }, 'Reset filters')
      )
    );
    return;
  }

  const cards = flights.map((flight) => {
    const isBest = flight.amenityScore >= 9.0;
    const scoreClass = flight.amenityScore >= 9.0 ? 'high' : flight.amenityScore >= 7.5 ? 'mid' : '';

    const chips = [];
    if (flight.amenities.wifi) chips.push(h('span', { class: 'badge badge-neutral' }, svgIcon('wifi', 'icon icon-sm'), 'Wi-Fi'));
    if (flight.amenities.legroom) chips.push(h('span', { class: 'badge badge-neutral' }, svgIcon('legroom', 'icon icon-sm'), 'Legroom'));
    if (flight.amenities.meal) chips.push(h('span', { class: 'badge badge-neutral' }, svgIcon('meal', 'icon icon-sm'), 'Meal'));
    if (flight.amenities.power) chips.push(h('span', { class: 'badge badge-neutral' }, svgIcon('power', 'icon icon-sm'), 'Power'));
    if (flight.amenities.entertainment) chips.push(h('span', { class: 'badge badge-neutral' }, svgIcon('screen', 'icon icon-sm'), 'Screen'));

    return h(
      'article',
      { class: `flight-card${isBest ? ' is-best' : ''}` },
      h(
        'div',
        { class: 'flight-card-main' },
        h(
          'div',
          { class: 'flight-route' },
          h(
            'div',
            {},
            h('div', { class: 'flight-time' }, flight.departureTime),
            h('div', { class: 'flight-code-sub' }, flight.originCode)
          ),
          h(
            'div',
            { class: 'flight-line-wrap' },
            h('span', { class: 'flight-duration' }, flight.duration),
            h('div', { class: 'flight-line', 'aria-hidden': 'true' }),
            h('span', { class: 'flight-stops' }, flight.stops)
          ),
          h(
            'div',
            { class: 'text-right' },
            h('div', { class: 'flight-time' }, flight.arrivalTime),
            h('div', { class: 'flight-code-sub' }, flight.destCode)
          )
        ),
        h(
          'div',
          { class: 'flex-col-center' },
          h('span', { class: 'score-label' }, 'Comfort'),
          h('div', { class: `score-ring ${scoreClass}`, title: `Amenity score ${flight.amenityScore}/10` }, flight.amenityScore.toFixed(1))
        ),
        h(
          'div',
          { class: 'flight-price-col' },
          h(
            'div',
            { class: 'text-right' },
            h('div', { class: 'flight-price' }, formatINR(flight.price)),
            h('div', { class: 'flight-price-sub' }, 'incl. taxes')
          ),
          h(
            'button',
            {
              type: 'button',
              class: 'btn btn-primary btn-sm',
              onclick: () => openFlightDetails(flight.id),
            },
            'Select seat'
          )
        )
      ),
      h(
        'div',
        { class: 'flight-card-foot' },
        h(
          'div',
          { class: 'flex-row-gap' },
          h('span', { class: 'airline-tag' }, flight.airline),
          h('span', { class: 'mono' }, flight.flightCode),
          h('span', {}, `· ${flight.planeModel}`),
          isBest ? h('span', { class: 'badge badge-accent' }, svgIcon('star', 'icon icon-sm'), 'Top Comfort') : null
        ),
        h('div', { class: 'amenity-chips' }, ...chips)
      )
    );
  });

  container.replaceChildren(...cards);
}

function resetFilters() {
  const slider = document.getElementById('filter-price-slider');
  slider.value = slider.max;
  document.getElementById('slider-price-display').textContent = formatINR(slider.max);
  document.getElementById('filter-max-amenities').checked = false;
  document.querySelectorAll('.amenity-filter').forEach((c) => (c.checked = false));
  document.querySelectorAll('.airline-filter').forEach((c) => (c.checked = true));
  fetchAndRenderFlights();
}

// =========================================================================
// Flight Details & Live Seat Map
// =========================================================================
async function openFlightDetails(flightId) {
  try {
    const query = state.search.depDate ? `?depDate=${encodeURIComponent(state.search.depDate)}` : '';
    const detail = await apiRequest(`/api/flights/${encodeURIComponent(flightId)}${query}`);
    state.selectedFlight = detail;
    state.selectedClass = state.search.cabinClass || 'Premium';
    state.selectedSeats = [];
    renderFlightDetails(detail);
    navigateTo('details-view');
  } catch (err) {
    showToast(err.message || 'Could not load flight details.', 'error');
  }
}

function renderFlightDetails(flight) {
  document.getElementById('detail-route').textContent = `${cityName(flight.origin)} to ${cityName(flight.dest)}`;
  document.getElementById('detail-flight-num').textContent = `${flight.airline} ${flight.flightCode} · ${state.search.depDate} · ${flight.planeModel}`;
  document.getElementById('detail-amenity-pill').textContent = `Comfort ${flight.amenityScore.toFixed(1)}/10`;
  document.getElementById('detail-dep-time').textContent = flight.departureTime;
  document.getElementById('detail-dep-airport').textContent = flight.origin;
  document.getElementById('detail-arr-time').textContent = flight.arrivalTime;
  document.getElementById('detail-arr-airport').textContent = flight.dest;
  document.getElementById('detail-duration').textContent = flight.duration;
  document.getElementById('detail-plane-model').textContent = `${flight.planeModel} cabin`;

  const specs = document.getElementById('detail-specs');
  specs.replaceChildren(
    h('div', { class: 'spec-item' }, h('strong', {}, flight.details.wifiSpeed), 'Wi-Fi'),
    h('div', { class: 'spec-item' }, h('strong', {}, flight.details.seatPitch), 'Seat pitch'),
    h('div', { class: 'spec-item' }, h('strong', {}, flight.details.powerOutlets), 'Power'),
    h('div', { class: 'spec-item' }, h('strong', {}, flight.details.screenSize), 'Entertainment')
  );

  renderSeatMap();
  updateFareSummary();
}

function renderSeatMap() {
  const host = document.getElementById('seat-grid-container');
  const flight = state.selectedFlight;
  if (!host || !flight) return;

  const { rows, letters, extraLegroomRows, extraLegroomFee, occupiedSeats } = flight.seatMap;
  const occupied = new Set(occupiedSeats);
  const extraRows = new Set(extraLegroomRows);

  const rowNodes = rows.map((rowNum) => {
    const isExtra = extraRows.has(rowNum);
    const makeBtn = (letter) => {
      const seatId = `${rowNum}${letter}`;
      const isOccupied = occupied.has(seatId);
      const isSelected = state.selectedSeats.includes(seatId);
      const classes = ['seat-btn'];
      if (isSelected) classes.push('selected');
      else if (isExtra && !isOccupied) classes.push('extra');
      const label = `Seat ${seatId}${isExtra ? `, Extra legroom +${formatINR(extraLegroomFee)}` : ', Standard'}, ${isOccupied ? 'occupied' : isSelected ? 'selected' : 'available'}`;
      return h(
        'button',
        {
          type: 'button',
          class: classes.join(' '),
          disabled: isOccupied,
          'aria-label': label,
          'aria-pressed': String(isSelected),
          onclick: () => toggleSeat(seatId),
        },
        isOccupied ? '×' : isSelected ? seatId : isExtra ? 'E' : letter
      );
    };

    return h(
      'div',
      { class: 'seat-row' },
      makeBtn(letters[0]),
      makeBtn(letters[1]),
      makeBtn(letters[2]),
      h('span', { class: 'row-num', 'aria-hidden': 'true' }, String(rowNum)),
      makeBtn(letters[3]),
      makeBtn(letters[4]),
      makeBtn(letters[5])
    );
  });

  host.replaceChildren(...rowNodes);
  document.getElementById('selected-seat-badge').textContent = state.selectedSeats.length
    ? state.selectedSeats.join(', ')
    : 'None selected';
}

function toggleSeat(seatId) {
  if (state.selectedSeats.includes(seatId)) {
    state.selectedSeats = state.selectedSeats.filter((s) => s !== seatId);
  } else {
    if (state.selectedSeats.length >= state.search.passengers) {
      showToast(
        `Select ${state.search.passengers} seat${state.search.passengers > 1 ? 's' : ''} total for your travelers.`,
        'info'
      );
      return;
    }
    state.selectedSeats.push(seatId);
  }
  renderSeatMap();
  updateFareSummary();
}

function updateFareSummary() {
  const flight = state.selectedFlight;
  if (!flight) return;

  document.querySelectorAll('.class-btn').forEach((btn) => {
    btn.setAttribute('aria-pressed', String(btn.dataset.class === state.selectedClass));
  });

  const mult = CLASS_MULTIPLIERS[state.selectedClass] || 1.0;
  const pax = state.search.passengers;
  const extraRows = new Set(flight.seatMap.extraLegroomRows);
  const extraCount = state.selectedSeats.filter((seat) => extraRows.has(parseInt(seat, 10))).length;

  const base = Math.round(flight.basePrice * mult) * pax;
  const tax = flight.taxPrice * pax;
  const upgrade = extraCount * flight.seatMap.extraLegroomFee;
  const total = base + tax + upgrade;

  document.getElementById('side-total-price').textContent = formatINR(total);
  document.getElementById('side-tag').textContent = CLASS_TAGS[state.selectedClass] || 'Standard';
  document.getElementById('breakdown-base-label').textContent = `Base fare (${pax} traveler${pax > 1 ? 's' : ''})`;
  document.getElementById('breakdown-base').textContent = formatINR(base);
  document.getElementById('breakdown-tax').textContent = formatINR(tax);
  document.getElementById('seat-upgrade-row').hidden = upgrade === 0;
  document.getElementById('breakdown-upgrade').textContent = `+${formatINR(upgrade)}`;
  document.getElementById('breakdown-total').textContent = formatINR(total);
}

// =========================================================================
// Passenger Form & Booking Confirmation
// =========================================================================
function openBookingView() {
  if (!state.selectedFlight) return;
  if (state.selectedSeats.length !== state.search.passengers) {
    showToast(
      `Please select exactly ${state.search.passengers} seat${state.search.passengers > 1 ? 's' : ''} before continuing.`,
      'info'
    );
    return;
  }
  if (!state.user) {
    state.pendingBookingRedirect = true;
    showToast('Sign in or create an account to confirm your booking.', 'info');
    openAuthModal('login');
    return;
  }

  document.getElementById('form-email').value = state.user.email;
  document.getElementById('booking-error-banner').hidden = true;
  const host = document.getElementById('dynamic-passengers-container');

  const nameParts = state.user.name.trim().split(/\s+/);
  const cards = state.selectedSeats.map((seatId, idx) =>
    h(
      'div',
      { class: 'passenger-card form-stack', dataset: { seat: seatId } },
      h(
        'div',
        { class: 'space-between' },
        h('h2', { class: 'card-heading' }, `Passenger ${idx + 1}`),
        h('span', { class: 'badge badge-brand' }, `Seat ${seatId} · ${state.selectedClass}`)
      ),
      h(
        'div',
        { class: 'form-grid-2' },
        h(
          'div',
          { class: 'field' },
          h('label', { class: 'field-label', for: `pax-first-${idx}` }, 'First name'),
          h('input', {
            type: 'text',
            id: `pax-first-${idx}`,
            class: 'input pax-first',
            autocomplete: idx === 0 ? 'given-name' : 'off',
            value: idx === 0 ? nameParts[0] || '' : '',
            required: true,
          })
        ),
        h(
          'div',
          { class: 'field' },
          h('label', { class: 'field-label', for: `pax-last-${idx}` }, 'Last name'),
          h('input', {
            type: 'text',
            id: `pax-last-${idx}`,
            class: 'input pax-last',
            autocomplete: idx === 0 ? 'family-name' : 'off',
            value: idx === 0 ? nameParts.slice(1).join(' ') : '',
            required: true,
          })
        )
      ),
      h(
        'div',
        { class: 'form-grid-2' },
        h(
          'div',
          { class: 'field' },
          h('label', { class: 'field-label', for: `pax-passport-${idx}` }, 'Passport / ID number'),
          h('input', {
            type: 'text',
            id: `pax-passport-${idx}`,
            class: 'input pax-passport mono',
            placeholder: 'A12345678',
            pattern: '[A-Za-z0-9\\-]{4,32}',
            required: true,
          })
        ),
        h(
          'div',
          { class: 'field' },
          h('label', { class: 'field-label', for: `pax-dob-${idx}` }, 'Date of birth'),
          h('input', {
            type: 'date',
            id: `pax-dob-${idx}`,
            class: 'input pax-dob',
            autocomplete: idx === 0 ? 'bday' : 'off',
            max: getLocalYMD(),
            required: true,
          })
        )
      )
    )
  );

  host.replaceChildren(...cards);
  navigateTo('booking-view');
}

async function handleBookingSubmit(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const banner = document.getElementById('booking-error-banner');
  const submitBtn = document.getElementById('confirm-booking-btn');
  banner.hidden = true;

  if (!form.checkValidity()) {
    form.reportValidity();
    return;
  }

  const passengers = Array.from(document.querySelectorAll('.passenger-card')).map((card) => ({
    firstName: card.querySelector('.pax-first').value.trim(),
    lastName: card.querySelector('.pax-last').value.trim(),
    passport: card.querySelector('.pax-passport').value.trim(),
    dob: card.querySelector('.pax-dob').value,
    seat: card.dataset.seat,
  }));

  submitBtn.disabled = true;
  try {
    const res = await apiRequest('/api/bookings', {
      method: 'POST',
      token: state.token,
      body: {
        flightId: state.selectedFlight.id,
        depDate: state.search.depDate,
        flightClass: state.selectedClass,
        contactEmail: document.getElementById('form-email').value.trim(),
        passengers,
      },
    });
    state.lastBookings = res.bookings || [];
    renderTickets(state.lastBookings, document.getElementById('success-tickets-list'), { allowCancel: false });
    addNotification(
      'Booking confirmed',
      `${state.lastBookings.length} ticket${state.lastBookings.length > 1 ? 's' : ''} booked on ${state.selectedFlight.flightCode}.`
    );
    showToast('Your flight is confirmed!', 'success');
    navigateTo('success-view');
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      state.user = null;
      updateAuthUI();
      openAuthModal('login');
      return;
    }
    banner.textContent = err.message || 'Could not complete booking.';
    banner.hidden = false;
  } finally {
    submitBtn.disabled = false;
  }
}

function renderTickets(bookings, container, { allowCancel = true } = {}) {
  if (!container) return;
  if (!bookings.length) {
    container.replaceChildren(
      h(
        'div',
        { class: 'empty-state' },
        svgIcon('ticket', 'icon icon-xl text-subtle'),
        h('h3', {}, 'No booked trips yet'),
        h('p', {}, 'Search flights and pick a seat to see your boarding passes here.'),
        h(
          'button',
          { type: 'button', class: 'btn btn-primary btn-sm', onclick: () => navigateTo('search-view') },
          'Search flights'
        )
      )
    );
    return;
  }

  const cards = bookings.map((b) =>
    h(
      'article',
      { class: 'ticket-card' },
      h(
        'div',
        { class: 'ticket-top' },
        h('span', {}, `${b.flight.airline} · ${b.flight.flightCode} · ${b.depDate}`),
        h('span', { class: 'conf-code' }, b.confCode)
      ),
      h(
        'div',
        { class: 'ticket-body' },
        h(
          'div',
          { class: 'ticket-meta' },
          h(
            'div',
            {},
            h('span', { class: 'field-label' }, 'Passenger'),
            h('div', { class: 'font-bold' }, b.passengerName)
          ),
          h(
            'div',
            { class: 'text-right' },
            h('span', { class: 'field-label' }, 'Seat & cabin'),
            h('div', { class: 'font-bold text-brand' }, `${b.seat} · ${b.class} · ${b.price}`)
          )
        ),
        h(
          'div',
          { class: 'flight-route' },
          h(
            'div',
            {},
            h('div', { class: 'flight-time' }, b.flight.departureTime),
            h('div', { class: 'flight-code-sub' }, `${cityName(b.flight.origin)} (${airportCode(b.flight.origin)})`)
          ),
          h(
            'div',
            { class: 'flight-line-wrap' },
            h('span', { class: 'flight-duration' }, b.flight.duration),
            h('div', { class: 'flight-line', 'aria-hidden': 'true' }),
            h('span', { class: 'flight-stops' }, b.flight.stops)
          ),
          h(
            'div',
            { class: 'text-right' },
            h('div', { class: 'flight-time' }, b.flight.arrivalTime),
            h('div', { class: 'flight-code-sub' }, `${cityName(b.flight.dest)} (${airportCode(b.flight.dest)})`)
          )
        ),
        h(
          'div',
          { class: 'ticket-actions' },
          h(
            'a',
            {
              href: buildGoogleCalendarUrl(b),
              target: '_blank',
              rel: 'noopener noreferrer',
              class: 'btn btn-secondary btn-sm',
            },
            svgIcon('calendar', 'icon icon-sm'),
            'Google Calendar'
          ),
          h(
            'button',
            {
              type: 'button',
              class: 'btn btn-secondary btn-sm',
              onclick: () => downloadBookingIcs(b, state.token),
            },
            svgIcon('download', 'icon icon-sm'),
            'Download .ics'
          ),
          h(
            'button',
            {
              type: 'button',
              class: 'btn btn-secondary btn-sm',
              onclick: () => openShareModal(b),
            },
            svgIcon('share', 'icon icon-sm'),
            'Share'
          ),
          allowCancel
            ? h(
                'button',
                {
                  type: 'button',
                  class: 'btn btn-danger-ghost btn-sm ml-auto',
                  onclick: () => cancelSingleBooking(b.confCode),
                },
                svgIcon('trash', 'icon icon-sm'),
                'Cancel'
              )
            : null
        )
      )
    )
  );
  container.replaceChildren(...cards);
}

// =========================================================================
// Dashboard: Bookings, Price Trend SVG & Alerts
// =========================================================================
async function loadDashboardData() {
  if (!state.user) return;
  document.getElementById('dashboard-welcome').textContent = `Welcome back, ${state.user.name.split(/\s+/)[0]}`;

  try {
    const [bookings, alerts, history] = await Promise.all([
      apiRequest('/api/bookings', { token: state.token }),
      apiRequest('/api/alerts', { token: state.token }),
      apiRequest(
        `/api/price-history?origin=${encodeURIComponent(state.search.origin)}&dest=${encodeURIComponent(state.search.dest)}`
      ),
    ]);
    state.bookings = bookings || [];
    state.alerts = alerts || [];
    document.getElementById('dashboard-trips-count').textContent = `${state.bookings.length} trip${state.bookings.length === 1 ? '' : 's'}`;
    renderTickets(state.bookings, document.getElementById('dashboard-trips-container'), { allowCancel: true });
    renderAlertsList();
    renderPriceTrend(history);
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      state.user = null;
      updateAuthUI();
      openAuthModal('login');
      return;
    }
    showToast(err.message || 'Could not load dashboard.', 'error');
  }
}

function renderPriceTrend(history) {
  if (!history || !history.points?.length) return;
  document.getElementById('trend-route').textContent = `${history.originCode} → ${history.destCode}`;
  document.getElementById('trend-change').textContent = history.changeFormatted;
  document.getElementById('trend-current').textContent = `Current: ${history.currentFormatted}`;

  const svg = document.getElementById('trend-svg');
  const pts = history.points;
  const min = Math.min(...pts);
  const max = Math.max(...pts);
  const range = Math.max(max - min, 1);
  const coords = pts.map((v, i) => {
    const x = (i / (pts.length - 1)) * 304 + 8;
    const y = 76 - ((v - min) / range) * 60;
    return [x, y];
  });
  const d = coords.map(([x, y], i) => `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`).join(' ');
  const SVG_NS = 'http://www.w3.org/2000/svg';
  const line = document.createElementNS(SVG_NS, 'path');
  line.setAttribute('d', d);
  line.setAttribute('fill', 'none');
  line.setAttribute('stroke', 'var(--brand)');
  line.setAttribute('stroke-width', '2.5');
  line.setAttribute('stroke-linecap', 'round');
  line.setAttribute('stroke-linejoin', 'round');

  const last = coords[coords.length - 1];
  const dot = document.createElementNS(SVG_NS, 'circle');
  dot.setAttribute('cx', last[0].toFixed(1));
  dot.setAttribute('cy', last[1].toFixed(1));
  dot.setAttribute('r', '4');
  dot.setAttribute('fill', 'var(--brand)');

  svg.replaceChildren(line, dot);
}

function renderAlertsList() {
  const host = document.getElementById('dashboard-alerts-container');
  if (!host) return;
  if (!state.alerts.length) {
    host.replaceChildren(
      h('p', { class: 'text-xs text-muted' }, 'No route alerts yet. Subscribe on the home page to track fares.')
    );
    return;
  }
  host.replaceChildren(
    ...state.alerts.map((alert) =>
      h(
        'div',
        { class: 'alert-row' },
        h(
          'div',
          {},
          h('strong', {}, `${airportCode(alert.origin)} → ${airportCode(alert.dest)}`),
          h('div', { class: 'text-xs text-muted' }, `${cityName(alert.origin)} to ${cityName(alert.dest)}`)
        ),
        h(
          'button',
          {
            type: 'button',
            class: 'btn btn-danger-ghost btn-sm',
            'aria-label': `Remove alert for ${alert.origin} to ${alert.dest}`,
            onclick: () => deleteAlert(alert.id),
          },
          svgIcon('close', 'icon icon-sm')
        )
      )
    )
  );
}

async function cancelSingleBooking(confCode) {
  const ok = await confirmAction({
    title: `Cancel booking ${confCode}?`,
    message: 'This releases your seat immediately and removes the ticket from your account.',
    confirmLabel: 'Cancel booking',
    cancelLabel: 'Keep ticket',
  });
  if (!ok) return;
  try {
    await apiRequest(`/api/bookings/${encodeURIComponent(confCode)}`, {
      method: 'DELETE',
      token: state.token,
    });
    showToast(`Booking ${confCode} cancelled.`, 'success');
    await loadDashboardData();
  } catch (err) {
    showToast(err.message || 'Could not cancel booking.', 'error');
  }
}

async function clearAllBookings() {
  if (!state.bookings.length) return;
  const ok = await confirmAction({
    title: 'Clear all bookings?',
    message: 'All saved tickets in your account will be permanently removed.',
    confirmLabel: 'Clear all',
    cancelLabel: 'Keep trips',
  });
  if (!ok) return;
  try {
    await apiRequest('/api/bookings', { method: 'DELETE', token: state.token });
    showToast('All bookings cleared.', 'info');
    await loadDashboardData();
  } catch (err) {
    showToast(err.message || 'Could not clear bookings.', 'error');
  }
}

async function deleteAlert(alertId) {
  try {
    await apiRequest(`/api/alerts/${alertId}`, { method: 'DELETE', token: state.token });
    state.alerts = state.alerts.filter((a) => a.id !== alertId);
    renderAlertsList();
    showToast('Price alert removed.', 'info');
  } catch (err) {
    showToast(err.message || 'Could not remove alert.', 'error');
  }
}

async function handlePriceAlertSubmit(event) {
  event.preventDefault();
  const form = event.currentTarget;
  if (!form.checkValidity()) {
    form.reportValidity();
    return;
  }
  const email = document.getElementById('alert-email').value.trim();
  const origin = document.getElementById('search-origin').value.trim() || 'Delhi (DEL)';
  const dest = document.getElementById('search-dest').value.trim() || 'Mumbai (BOM)';
  try {
    const res = await apiRequest('/api/alerts', {
      method: 'POST',
      body: { email, origin, dest },
    });
    showToast(res.message, 'success');
    addNotification('Price alert active', `${res.origin} to ${res.dest}`);
    form.reset();
  } catch (err) {
    showToast(err.message || 'Could not save price alert.', 'error');
  }
}

// =========================================================================
// Share Modal
// =========================================================================
function openShareModal(booking) {
  const text =
    `SkyBound Ticket Confirmation\n` +
    `Confirmation: ${booking.confCode}\n` +
    `Passenger: ${booking.passengerName}\n` +
    `Flight: ${booking.flight.airline} ${booking.flight.flightCode}\n` +
    `Route: ${booking.flight.origin} → ${booking.flight.dest}\n` +
    `Date: ${booking.depDate} (${booking.flight.departureTime} – ${booking.flight.arrivalTime})\n` +
    `Seat: ${booking.seat} (${booking.class})`;
  document.getElementById('share-preview-text').textContent = text;
  document.getElementById('share-modal').showModal();
}

// =========================================================================
// Initialization
// =========================================================================
function initDatePickers() {
  const dep = document.getElementById('search-dep-date');
  const ret = document.getElementById('search-ret-date');
  const today = getLocalYMD();
  const nextWeekDate = new Date();
  nextWeekDate.setDate(nextWeekDate.getDate() + 7);
  const nextWeek = getLocalYMD(nextWeekDate);

  dep.min = today;
  ret.min = today;
  dep.value = today;
  ret.value = nextWeek;
  state.search.depDate = today;
  state.search.retDate = nextWeek;

  dep.addEventListener('change', () => {
    ret.min = dep.value || today;
    if (ret.value && ret.value < dep.value) ret.value = dep.value;
  });
}

function wireEvents() {
  // Navigation buttons & links
  document.querySelectorAll('[data-nav]').forEach((el) => {
    el.addEventListener('click', (e) => {
      e.preventDefault();
      navigateTo(el.dataset.nav);
    });
  });

  // Mobile drawer
  const drawer = document.getElementById('mobile-drawer');
  document.getElementById('mobile-menu-trigger')?.addEventListener('click', () => drawer.showModal());
  document.getElementById('mobile-drawer-close')?.addEventListener('click', () => drawer.close());
  document.querySelectorAll('[data-drawer-nav]').forEach((btn) => {
    btn.addEventListener('click', () => {
      drawer.close();
      navigateTo(btn.dataset.drawerNav);
    });
  });
  document.getElementById('drawer-auth-btn')?.addEventListener('click', () => {
    drawer.close();
    if (state.user) handleLogout();
    else openAuthModal('login');
  });

  // Profile trigger opens popover when logged in, auth modal when signed out
  const profilePopover = document.getElementById('profile-popover');
  document.getElementById('profile-trigger')?.addEventListener('click', () => {
    if (!state.user) {
      openAuthModal('login');
      return;
    }
    if (profilePopover.showPopover) {
      profilePopover.togglePopover();
    }
  });
  document.getElementById('menu-dashboard-btn')?.addEventListener('click', () => {
    profilePopover.hidePopover?.();
    navigateTo('dashboard-view');
  });
  document.getElementById('menu-logout-btn')?.addEventListener('click', () => {
    profilePopover.hidePopover?.();
    handleLogout();
  });

  // Notifications
  document.getElementById('clear-notifications-btn')?.addEventListener('click', () => {
    state.notifications = [];
    renderNotifications();
    document.getElementById('notification-dot').hidden = true;
  });
  document.getElementById('notif-trigger')?.addEventListener('click', () => {
    document.getElementById('notification-dot').hidden = true;
  });

  // Trip type & route swap
  document.getElementById('trip-round')?.addEventListener('click', () => setTripType('round'));
  document.getElementById('trip-oneway')?.addEventListener('click', () => setTripType('oneway'));
  document.getElementById('swap-route-btn')?.addEventListener('click', () => {
    const o = document.getElementById('search-origin');
    const d = document.getElementById('search-dest');
    [o.value, d.value] = [d.value, o.value];
  });

  // Forms
  document.getElementById('flight-search-form')?.addEventListener('submit', (e) => {
    e.preventDefault();
    runFlightSearch();
  });
  document.getElementById('price-alert-form')?.addEventListener('submit', handlePriceAlertSubmit);
  document.getElementById('passenger-form')?.addEventListener('submit', handleBookingSubmit);
  document.getElementById('auth-form')?.addEventListener('submit', handleAuthSubmit);
  document.getElementById('otp-form')?.addEventListener('submit', handleOtpSubmit);

  // Filters & sorting
  document.getElementById('filter-price-slider')?.addEventListener('input', (e) => {
    document.getElementById('slider-price-display').textContent = formatINR(e.target.value);
  });
  document.getElementById('filter-price-slider')?.addEventListener('change', () => fetchAndRenderFlights());
  document.getElementById('filter-max-amenities')?.addEventListener('change', () => fetchAndRenderFlights());
  document.querySelectorAll('.amenity-filter').forEach((c) => c.addEventListener('change', () => fetchAndRenderFlights()));
  document.getElementById('sort-select')?.addEventListener('change', () => fetchAndRenderFlights());
  document.getElementById('reset-filters-btn')?.addEventListener('click', resetFilters);

  // Details & class switcher
  document.querySelectorAll('.class-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.selectedClass = btn.dataset.class;
      updateFareSummary();
    });
  });
  document.getElementById('proceed-booking-btn')?.addEventListener('click', openBookingView);

  // Dashboard actions
  document.getElementById('clear-bookings-btn')?.addEventListener('click', clearAllBookings);

  // Auth modal tabs & close buttons
  document.querySelectorAll('[data-auth-tab]').forEach((btn) => {
    btn.addEventListener('click', () => setAuthTab(btn.dataset.authTab));
  });
  document.getElementById('auth-close-btn')?.addEventListener('click', () => document.getElementById('auth-modal').close());
  document.getElementById('otp-close-btn')?.addEventListener('click', () => document.getElementById('otp-modal').close());
  document.getElementById('share-close-btn')?.addEventListener('click', () => document.getElementById('share-modal').close());
  document.getElementById('copy-share-btn')?.addEventListener('click', async () => {
    const text = document.getElementById('share-preview-text').textContent;
    try {
      await navigator.clipboard.writeText(text);
      showToast('Ticket details copied to clipboard.', 'success');
      document.getElementById('share-modal').close();
    } catch {
      showToast('Could not copy automatically. Select and copy manually.', 'error');
    }
  });

  // Browser back/forward
  window.addEventListener('popstate', (event) => {
    const target = event.state?.viewId || 'search-view';
    navigateTo(target, { pushState: false });
  });
}

async function init() {
  initTheme();
  initDatePickers();
  attachDialogLightDismissFallback();
  initAriaInvalidSync();
  initCombobox('search-origin', 'origin-suggestions');
  initCombobox('search-dest', 'dest-suggestions');
  renderNotifications();
  wireEvents();

  await Promise.all([loadInitialCatalog(), restoreSession()]);
}

init();

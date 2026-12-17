"use strict";

const DEPARTMENTS = [
  "All",
  "Finance",
  "FP&A",
  "Accounting",
  "HR",
  "Sales",
  "Marketing",
  "Product",
  "Engineering",
  "Operations",
  "Legal",
  "Customer Support",
  "Other",
];

// High-contrast palette for fallback coloured letter tiles
const LETTER_COLORS = [
  "#059669",
  "#4f46e5",
  "#0284c7",
  "#d97706",
  "#7c3aed",
  "#db2777",
  "#0d9488",
  "#ea580c",
  "#2563eb",
  "#e11d48",
];

const state = {
  data: null,
  search: "",
  department: "All",
  sort: "count-desc",
  hiringOnly: false,
  activeCompanyId: null,
  showAllInModal: false,
};

const els = {
  statTrackedBadge: document.getElementById("stat-tracked-badge"),
  statTracked: document.getElementById("stat-tracked"),
  statOpen: document.getElementById("stat-open"),
  statRefresh: document.getElementById("stat-refresh"),
  downloadJsonBtn: document.getElementById("download-json-btn"),
  searchInput: document.getElementById("search-input"),
  sortSelect: document.getElementById("sort-select"),
  hiringOnlyBtn: document.getElementById("hiring-only-btn"),
  showingCount: document.getElementById("showing-count"),
  deptPills: document.getElementById("dept-pills"),
  cardsGrid: document.getElementById("cards-grid"),
  modal: document.getElementById("company-modal"),
  modalLogoBox: document.getElementById("modal-logo-box"),
  modalTitle: document.getElementById("modal-title"),
  modalStatusPill: document.getElementById("modal-status-pill"),
  modalMeta: document.getElementById("modal-meta"),
  modalCareersLink: document.getElementById("modal-careers-link"),
  modalCloseBtn: document.getElementById("modal-close-btn"),
  modalSubbar: document.getElementById("modal-subbar"),
  modalBody: document.getElementById("modal-body"),
};

function hashColor(str) {
  let h = 0;
  for (let i = 0; i < str.length; i += 1) {
    h = (h * 31 + str.charCodeAt(i)) >>> 0;
  }
  return LETTER_COLORS[h % LETTER_COLORS.length];
}

function initialsFor(name) {
  const words = name.replace(/[^a-zA-Z0-9\s]/g, " ").trim().split(/\s+/);
  if (words.length >= 2) {
    return (words[0][0] + words[1][0]).toUpperCase();
  }
  return name.slice(0, 2).toUpperCase();
}

function createLogoElement(company) {
  const wrapper = document.createElement("div");
  wrapper.className = "logo-box";

  const letterTile = document.createElement("span");
  letterTile.className = "letter-tile";
  letterTile.style.background = hashColor(company.name);
  letterTile.textContent = initialsFor(company.name);

  if (!company.domain) {
    wrapper.appendChild(letterTile);
    return wrapper;
  }

  const img = document.createElement("img");
  img.className = "logo-img";
  img.alt = "";
  img.loading = "lazy";
  img.referrerPolicy = "no-referrer";
  img.src = `https://www.google.com/s2/favicons?domain=${encodeURIComponent(company.domain)}&sz=128`;

  img.addEventListener("error", () => {
    img.remove();
    if (!letterTile.isConnected) wrapper.appendChild(letterTile);
  });

  img.addEventListener("load", () => {
    // Google returns a 16x16 generic globe when no favicon exists
    if (img.naturalWidth <= 16 && img.naturalHeight <= 16) {
      img.remove();
      if (!letterTile.isConnected) wrapper.appendChild(letterTile);
    }
  });

  wrapper.appendChild(img);
  return wrapper;
}

function formatRefreshDate(isoString) {
  if (!isoString) return "Unavailable";
  const d = new Date(isoString);
  if (Number.isNaN(d.getTime())) return isoString;

  const datePart = new Intl.DateTimeFormat("en-US", {
    timeZone: "Asia/Kolkata",
    month: "short",
    day: "numeric",
    year: "numeric",
  }).format(d);

  const timePart = new Intl.DateTimeFormat("en-IN", {
    timeZone: "Asia/Kolkata",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(d);

  return `${datePart} · ${timePart} IST`;
}

function getTierInfo(company, count) {
  if (company.status !== "ok") {
    return {
      cardClass: "card-tier-unavail",
      pillClass: "pill-unavail",
      pillText: "UNVERIFIED",
      countText: "DATA UNAVAILABLE",
    };
  }
  if (count === 0) {
    return {
      cardClass: "card-tier-0",
      pillClass: "pill-0",
      pillText: "0 OPEN JOBS",
      countText: "0 Open Jobs",
    };
  }
  const jobWord = count === 1 ? "Open Job" : "Open Jobs";
  if (count >= 20) {
    return {
      cardClass: "card-tier-20",
      pillClass: "pill-20",
      pillText: `${count} OPEN`,
      countText: `${count} ${jobWord}`,
    };
  }
  if (count >= 10) {
    return {
      cardClass: "card-tier-10",
      pillClass: "pill-10",
      pillText: `${count} OPEN`,
      countText: `${count} ${jobWord}`,
    };
  }
  if (count >= 5) {
    return {
      cardClass: "card-tier-5",
      pillClass: "pill-5",
      pillText: `${count} OPEN`,
      countText: `${count} ${jobWord}`,
    };
  }
  return {
    cardClass: "card-tier-1",
    pillClass: "pill-1",
    pillText: `${count} OPEN`,
    countText: `${count} ${jobWord}`,
  };
}

function getMatchingJobs(company) {
  if (company.status !== "ok") return [];
  const q = state.search.trim().toLowerCase();
  const dept = state.department;

  const companyMatchesQuery =
    !q ||
    company.name.toLowerCase().includes(q) ||
    company.sector.toLowerCase().includes(q);

  return (company.jobs || []).filter((job) => {
    const deptOk = dept === "All" || job.department === dept;
    if (!deptOk) return false;
    if (!q) return true;
    if (companyMatchesQuery) return true;
    return (
      job.title.toLowerCase().includes(q) ||
      job.location.toLowerCase().includes(q) ||
      job.department.toLowerCase().includes(q)
    );
  });
}

function isCompanyVisible(company) {
  const q = state.search.trim().toLowerCase();
  const matchingJobs = getMatchingJobs(company);

  if (state.hiringOnly) {
    if (company.status !== "ok" || matchingJobs.length === 0) {
      return false;
    }
  }

  if (company.status !== "ok") {
    if (state.department !== "All") return false;
    if (!q) return true;
    return (
      company.name.toLowerCase().includes(q) ||
      company.sector.toLowerCase().includes(q)
    );
  }

  if (!q && state.department === "All") return true;

  if (
    q &&
    (company.name.toLowerCase().includes(q) ||
      company.sector.toLowerCase().includes(q))
  ) {
    if (state.department === "All") return true;
    return matchingJobs.length > 0;
  }

  return matchingJobs.length > 0;
}

function sortCompanies(items) {
  return [...items].sort((a, b) => {
    if (state.sort === "name-asc") {
      return a.company.name.localeCompare(b.company.name);
    }

    const aOk = a.company.status === "ok" ? 1 : 0;
    const bOk = b.company.status === "ok" ? 1 : 0;
    if (aOk !== bOk) return bOk - aOk;

    if (state.sort === "count-asc") {
      if (a.count !== b.count) return a.count - b.count;
    } else {
      if (a.count !== b.count) return b.count - a.count;
    }
    return a.company.name.localeCompare(b.company.name);
  });
}

function renderTopStats() {
  const { data } = state;
  els.statTrackedBadge.textContent = String(data.totalCompanies);
  els.statTracked.textContent = `${data.totalCompanies} Companies`;
  els.statOpen.textContent = `${data.totalBengaluruJobs.toLocaleString("en-IN")} Positions`;
  els.statRefresh.textContent = formatRefreshDate(data.lastCheckedAt);
}

function renderDeptPills() {
  const counts = Object.fromEntries(DEPARTMENTS.map((d) => [d, 0]));
  for (const c of state.data.companies) {
    if (c.status !== "ok") continue;
    for (const j of c.jobs || []) {
      counts.All += 1;
      const dept = DEPARTMENTS.includes(j.department) ? j.department : "Other";
      counts[dept] += 1;
    }
  }

  els.deptPills.replaceChildren();
  for (const dept of DEPARTMENTS) {
    const btn = document.createElement("button");
    btn.type = "button";
    const isActive = state.department === dept;
    btn.className = `dept-pill-btn${isActive ? " active" : ""}`;
    btn.setAttribute("aria-pressed", String(isActive));

    const label = document.createElement("span");
    label.textContent = dept;
    btn.appendChild(label);

    if (dept !== "All" && counts[dept] > 0) {
      const badge = document.createElement("span");
      badge.className = "dept-pill-count";
      badge.textContent = String(counts[dept]);
      btn.appendChild(badge);
    }

    btn.addEventListener("click", () => {
      state.department = dept;
      renderDeptPills();
      renderCards();
    });
    els.deptPills.appendChild(btn);
  }
}

function renderCards() {
  const visible = state.data.companies
    .filter(isCompanyVisible)
    .map((company) => {
      const jobs = getMatchingJobs(company);
      return {
        company,
        jobs,
        count: company.status === "ok" ? jobs.length : -1,
      };
    });

  const sorted = sortCompanies(visible);
  els.showingCount.innerHTML = `Showing <strong>${sorted.length}</strong> of ${state.data.totalCompanies} startups`;

  els.cardsGrid.replaceChildren();
  if (sorted.length === 0) {
    const empty = document.createElement("div");
    empty.className = "empty-banner";
    empty.textContent =
      "No matching startups or Bengaluru roles found. Try clearing your search or turning off 'Currently hiring only'.";
    els.cardsGrid.appendChild(empty);
    return;
  }

  for (const { company, count } of sorted) {
    const tier = getTierInfo(company, count);
    const card = document.createElement("button");
    card.type = "button";
    card.className = `company-card ${tier.cardClass}`;
    card.setAttribute(
      "aria-label",
      `${company.name}, ${tier.countText}, ${company.sector}`
    );

    const top = document.createElement("div");
    top.className = "card-top";
    top.appendChild(createLogoElement(company));

    const pill = document.createElement("span");
    pill.className = `status-pill ${tier.pillClass}`;
    pill.innerHTML = `<span class="pill-dot" aria-hidden="true"></span>${escapeHtml(tier.pillText)}`;
    top.appendChild(pill);

    const body = document.createElement("div");
    body.className = "card-body";
    body.innerHTML = `
      <div class="card-name">${escapeHtml(company.name)}</div>
      <div class="card-count">${escapeHtml(tier.countText)}</div>
      <div class="card-sector">${escapeHtml(company.sector)}</div>
    `;

    card.appendChild(top);
    card.appendChild(body);
    card.addEventListener("click", () => openModal(company.id));
    els.cardsGrid.appendChild(card);
  }
}

function openModal(companyId) {
  state.activeCompanyId = companyId;
  state.showAllInModal = false;
  renderModal();
  els.modal.hidden = false;
  document.body.style.overflow = "hidden";
  els.modalCloseBtn.focus();
}

function closeModal() {
  els.modal.hidden = true;
  state.activeCompanyId = null;
  document.body.style.overflow = "";
}

function renderModal() {
  const company = state.data.companies.find((c) => c.id === state.activeCompanyId);
  if (!company) return;

  const logoEl = createLogoElement(company);
  logoEl.classList.add("logo-box-lg");
  els.modalLogoBox.replaceWith(logoEl);
  els.modalLogoBox = logoEl;

  els.modalTitle.textContent = company.name;
  els.modalCareersLink.href = company.careersUrl || company.boardUrl;

  const tier = getTierInfo(company, company.status === "ok" ? company.openCount : -1);
  els.modalStatusPill.className = `status-pill ${tier.pillClass}`;
  els.modalStatusPill.innerHTML = `<span class="pill-dot" aria-hidden="true"></span>${escapeHtml(tier.countText)}`;

  const sourceLabel = company.ats === "unverified" ? "Official Careers Link" : `${company.ats.toUpperCase()} Board`;
  els.modalMeta.textContent = `${company.sector} • ${company.hq} • ${sourceLabel} • Checked ${formatRefreshDate(company.checkedAt)}`;

  const filteredJobs = getMatchingJobs(company);
  const allJobs = company.jobs || [];
  const isFiltered =
    !state.showAllInModal &&
    (state.department !== "All" || state.search.trim() !== "") &&
    filteredJobs.length !== allJobs.length;
  const jobsToShow = state.showAllInModal ? allJobs : filteredJobs;

  els.modalSubbar.replaceChildren();
  const summary = document.createElement("span");
  if (company.status !== "ok") {
    summary.textContent = "Live job list unavailable for automated fetch.";
  } else if (allJobs.length === 0) {
    summary.textContent = "Verified 0 open Bengaluru roles at last refresh.";
  } else if (isFiltered) {
    summary.textContent = `Showing ${jobsToShow.length} matching of ${allJobs.length} open Bengaluru roles.`;
  } else {
    summary.textContent = `Showing all ${jobsToShow.length} open Bengaluru roles.`;
  }
  els.modalSubbar.appendChild(summary);

  if (company.status === "ok" && allJobs.length > 0 && filteredJobs.length !== allJobs.length) {
    const toggleBtn = document.createElement("button");
    toggleBtn.type = "button";
    toggleBtn.className = "modal-toggle-btn";
    toggleBtn.textContent = state.showAllInModal
      ? `Show filtered (${filteredJobs.length})`
      : `Show all ${allJobs.length} Bengaluru jobs`;
    toggleBtn.addEventListener("click", () => {
      state.showAllInModal = !state.showAllInModal;
      renderModal();
    });
    els.modalSubbar.appendChild(toggleBtn);
  }

  els.modalBody.replaceChildren();

  if (company.status !== "ok") {
    const notice = document.createElement("div");
    notice.className = "notice-card";
    notice.innerHTML = `
      <strong>Data Unavailable</strong><br />
      We could not pull a verified Bengaluru job list for <strong>${escapeHtml(company.name)}</strong> automatically
      (${escapeHtml(company.error || "No public ATS feed available")}).<br /><br />
      We never invent openings—please click <strong>Official Careers Page ↗</strong> above to view their live roles directly.
    `;
    els.modalBody.appendChild(notice);
    return;
  }

  if (allJobs.length === 0) {
    const notice = document.createElement("div");
    notice.className = "notice-card is-zero";
    notice.innerHTML = `
      <strong>0 Open Bengaluru Jobs</strong><br />
      We checked ${escapeHtml(company.name)}'s official ${escapeHtml(company.ats)} job board and verified there are currently
      <strong>0 open positions in Bengaluru</strong>.<br /><br />
      They may still have openings in other cities or remote teams—visit their <strong>Official Careers Page ↗</strong> above to check.
    `;
    els.modalBody.appendChild(notice);
    return;
  }

  if (jobsToShow.length === 0) {
    const notice = document.createElement("div");
    notice.className = "notice-card";
    notice.innerHTML = `
      <strong>No matching roles under current filters</strong><br />
      ${escapeHtml(company.name)} has ${allJobs.length} open Bengaluru roles, but none match your active department or search filter.
      Click <strong>Show all ${allJobs.length} Bengaluru jobs</strong> above to inspect them.
    `;
    els.modalBody.appendChild(notice);
    return;
  }

  for (const job of jobsToShow) {
    const item = document.createElement("div");
    item.className = "job-item";
    item.innerHTML = `
      <div>
        <div class="job-item-title">${escapeHtml(job.title)}</div>
        <div class="job-item-meta">
          <span class="job-dept-tag">${escapeHtml(job.department)}</span>
          <span>${escapeHtml(job.location)}</span>
        </div>
      </div>
      <a class="apply-btn" href="${escapeAttr(job.url)}" target="_blank" rel="noopener noreferrer">
        Apply ↗
      </a>
    `;
    els.modalBody.appendChild(item);
  }
}

function escapeHtml(str) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function escapeAttr(str) {
  try {
    const u = new URL(String(str));
    if (u.protocol === "https:" || u.protocol === "http:") {
      return escapeHtml(u.href);
    }
  } catch {
    // blocked
  }
  return "#";
}

function bindEvents() {
  els.searchInput.addEventListener("input", (e) => {
    state.search = e.target.value;
    renderCards();
  });

  els.sortSelect.addEventListener("change", (e) => {
    state.sort = e.target.value;
    renderCards();
  });

  els.hiringOnlyBtn.addEventListener("click", () => {
    state.hiringOnly = !state.hiringOnly;
    els.hiringOnlyBtn.classList.toggle("active", state.hiringOnly);
    els.hiringOnlyBtn.setAttribute("aria-pressed", String(state.hiringOnly));
    renderCards();
  });

  els.downloadJsonBtn.addEventListener("click", () => {
    if (!state.data) return;
    const blob = new Blob([JSON.stringify(state.data, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "bengaluru-startup-jobs.json";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  });

  els.modalCloseBtn.addEventListener("click", closeModal);
  els.modal.addEventListener("click", (e) => {
    if (e.target === els.modal) closeModal();
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !els.modal.hidden) {
      closeModal();
    }
  });
}

async function init() {
  bindEvents();
  try {
    const resp = await fetch("./data/jobs.json", { cache: "no-store" });
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    state.data = await resp.json();
    renderTopStats();
    renderDeptPills();
    renderCards();
  } catch (err) {
    els.cardsGrid.innerHTML = `<div class="empty-banner">Failed to load job data (${escapeHtml(err.message)}). Please refresh the page.</div>`;
    els.statRefresh.textContent = "Error";
  }
}

init();

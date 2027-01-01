const PAGE = 30;
const LEARN = {
  YouTube: "https://www.youtube.com/results?search_query=",
  Udemy: "https://www.udemy.com/courses/search/?q=",
  Coursera: "https://www.coursera.org/search?query=",
};
const $ = (id) => document.getElementById(id);
const number = new Intl.NumberFormat("en");
const date = new Intl.DateTimeFormat("en", { dateStyle: "medium" });

let latest; // latest.json: the first 30 jobs, the country list and the skill names
let view; // the country, or the world, being shown
let shown = PAGE;
let request = 0;

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

async function load(path) {
  const r = await fetch(`data/${path}`);
  if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
  return r.json();
}

function age(iso) {
  const days = Math.floor((Date.now() - new Date(iso)) / 864e5);
  if (days < 1) return "today";
  if (days === 1) return "yesterday";
  return days < 60 ? `${days} days ago` : `${Math.round(days / 30.4)} months ago`;
}

function place(job) {
  if (job.countries.includes("WW")) return "Remote, worldwide";
  const names = job.locations;
  const text = names.slice(0, 3).join("; ") + (names.length > 3 ? ` and ${names.length - 3} more` : "");
  if (!text) return job.remote ? "Remote" : "Location not given";
  return job.remote && !/remote/i.test(text) ? `${text} (remote)` : text;
}

/** A skill button that opens training searches inside `holder`, one skill at a time. */
function skillButton(id, holder, ...content) {
  const button = el("button", { type: "button" }, ...content);
  button.setAttribute("aria-expanded", "false");
  button.addEventListener("click", () => {
    const open = button.getAttribute("aria-expanded") === "true";
    holder.querySelector(".learn")?.remove();
    holder.querySelectorAll("[aria-expanded]").forEach((b) => b.setAttribute("aria-expanded", "false"));
    if (open) return;
    button.setAttribute("aria-expanded", "true");
    const { name, search } = latest.skills[id];
    const links = Object.entries(LEARN).map(([provider, url]) =>
      el("a", { href: url + encodeURIComponent(search), target: "_blank", rel: "noopener", textContent: provider }));
    const panel = el("div", { className: "learn" }, el("p", { textContent: `Find ${name} training on:` }), el("div", {}, ...links));
    (button.closest(".skills") ?? button).after(panel);
  });
  return button;
}

function jobItem(job) {
  const item = el("li");
  const title = el("a", { href: job.url, target: "_blank", rel: "noopener", textContent: job.title });
  const posted = el("time", { dateTime: job.posted, textContent: `${date.format(new Date(job.posted))}, ${age(job.posted)}` });
  item.append(
    el("h3", {}, title),
    el("p", { className: "meta", textContent: `${job.company} · ${place(job)}` }),
    el("p", { className: "meta" }, posted, ` · via ${job.source}`),
  );
  if (job.skills.length) {
    item.append(el("div", { className: "skills" }, ...job.skills.map((id) => skillButton(id, item, latest.skills[id].name))));
  }
  return item;
}

function drawJobs() {
  $("jobs").replaceChildren(...view.jobs.slice(0, shown).map(jobItem));
  drawMore();
}

function drawMore() {
  const count = Math.min(shown, view.jobs.length);
  $("status").textContent = `Showing the newest ${number.format(count)} of ${number.format(view.total)} jobs.`;
  $("more").hidden = count >= Math.min(view.total, 300);
}

function drawDemand() {
  const list = $("demand");
  $("demand-note").textContent = `Share of ${number.format(view.total)} open jobs that mention each skill.`;
  list.replaceChildren(...view.demand.slice(0, 15).map(([id, n]) => {
    const percent = Math.round((n / view.total) * 100);
    const bar = el("i");
    bar.style.width = `${percent}%`;
    return el("li", {}, skillButton(id, list, el("span", { textContent: latest.skills[id].name }), el("b", { textContent: `${percent}%` }), bar));
  }));
}

async function show(code) {
  const mine = ++request;
  const country = latest.countries.find(([c]) => c === code);
  $("country").value = country ? code : "";
  $("jobs-title").textContent = country ? `Latest jobs in ${country[1]}` : "Latest jobs worldwide";
  try {
    const data = country ? await load(`country/${code}.json`) : latest;
    if (mine !== request) return;
    view = data;
    shown = PAGE;
    drawJobs();
    drawDemand();
  } catch (error) {
    if (mine === request) fail(error);
  }
}

function fail(error) {
  console.error(error);
  $("status").textContent = "The jobs did not load. Reload the page to try again.";
}

$("country").addEventListener("change", (e) => {
  const code = e.target.value;
  history.pushState(null, "", code ? `?country=${code}` : location.pathname);
  show(code);
});

addEventListener("popstate", () => latest && show(new URLSearchParams(location.search).get("country")));

$("more").addEventListener("click", async () => {
  const mine = request;
  try {
    // The first page comes from a small file, the rest only when asked for.
    if (view === latest) {
      const all = await load("all.json");
      if (mine !== request) return;
      view = all;
    }
    const from = shown;
    shown += PAGE;
    $("jobs").append(...view.jobs.slice(from, shown).map(jobItem));
    drawMore();
    $("jobs").children[from]?.querySelector("a").focus();
  } catch (error) {
    fail(error);
  }
});

load("latest.json").then((data) => {
  latest = data;
  $("summary").textContent = `${number.format(data.total)} software engineering jobs from ${data.countries.length} countries. Updated ${date.format(new Date(data.updated))}.`;
  $("country").append(...data.countries.map(([code, name, n]) => el("option", { value: code, textContent: `${name} (${number.format(n)})` })));
  return show(new URLSearchParams(location.search).get("country"));
}).catch((error) => {
  $("summary").textContent = "";
  fail(error);
});

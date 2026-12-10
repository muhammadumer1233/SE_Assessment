// live checks while typing, the server checks again on save
(function () {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const form = $("#entry");
  const money = (x) => "Rs " + x.toLocaleString("en-PK", { maximumFractionDigits: 2 });

  // location dropdowns
  const prov = $("#province"), dist = $("#district_id"), uc = $("#union_council_id"), reg = $("#registrar_id");

  function reset(sel, msg) {
    sel.innerHTML = "";
    sel.add(new Option(msg, ""));
    sel.disabled = true;
  }
  async function fill(sel, url, label, emptyMsg) {
    reset(sel, "Loading…");
    const list = await (await fetch(url)).json();
    reset(sel, list.length ? "Choose…" : emptyMsg);
    list.forEach((x) => sel.add(new Option(label(x), x.id)));
    sel.disabled = !list.length;
  }
  prov.addEventListener("change", () => {
    reset(uc, "Choose a district first");
    reset(reg, "Choose a union council first");
    if (!prov.value) return reset(dist, "Choose a province first");
    fill(dist, `/api/districts?province=${encodeURIComponent(prov.value)}`, (d) => d.name, "No districts");
  });
  dist.addEventListener("change", () => {
    reset(reg, "Choose a union council first");
    if (!dist.value) return reset(uc, "Choose a district first");
    fill(uc, `/api/union_councils?district_id=${dist.value}`, (u) => `${u.name} (${u.uc_code})`, "No union councils");
  });
  const loadRegistrars = () => fill(reg, `/api/registrars?union_council_id=${uc.value}`,
    (r) => `${r.full_name} (${r.license_no})`, "No registrar licensed for this union council yet");
  uc.addEventListener("change", () => {
    if (!uc.value) return reset(reg, "Choose a union council first");
    loadRegistrars();
  });

  // searchable dropdowns over the real select
  function searchable(sel) {
    const wrap = document.createElement("div");
    wrap.className = "combo";
    const input = document.createElement("input");
    input.type = "text";
    input.autocomplete = "off";
    input.id = sel.id + "_search";
    input.setAttribute("role", "combobox");
    input.setAttribute("aria-autocomplete", "list");
    input.setAttribute("aria-expanded", "false");
    input.setAttribute("aria-controls", sel.id + "_list");
    const list = document.createElement("ul");
    list.id = sel.id + "_list";
    list.setAttribute("role", "listbox");
    list.hidden = true;
    wrap.append(input, list);
    sel.after(wrap);
    sel.classList.add("combo-native");
    sel.tabIndex = -1;
    sel.setAttribute("aria-hidden", "true");
    const label = document.querySelector(`label[for="${sel.id}"]`);
    if (label) label.htmlFor = input.id;
    const required = sel.required;
    sel.required = false; // the text box shows "required" instead

    let shown = [], active = -1;
    const options = () => Array.from(sel.options).filter((o) => o.value);
    const selectedText = () => (sel.value ? sel.options[sel.selectedIndex].text : "");

    function sync() {
      input.disabled = sel.disabled;
      input.placeholder = sel.options[0] ? sel.options[0].text : "";
      input.value = selectedText();
      input.setCustomValidity(required && !sel.disabled && !sel.value ? "Please choose from the list." : "");
    }
    function render() {
      list.innerHTML = "";
      shown.forEach((o, i) => {
        const li = document.createElement("li");
        li.id = `${sel.id}_opt_${i}`;
        li.setAttribute("role", "option");
        li.setAttribute("aria-selected", String(i === active));
        li.textContent = o.text;
        li.addEventListener("mousedown", (e) => { e.preventDefault(); choose(o); });
        list.appendChild(li);
      });
      if (!shown.length) list.innerHTML = '<li class="empty">No match</li>';
      list.hidden = false;
      input.setAttribute("aria-expanded", "true");
      input.setAttribute("aria-activedescendant", active >= 0 ? `${sel.id}_opt_${active}` : "");
      list.children[active]?.scrollIntoView({ block: "nearest" });
    }
    function open(filter) {
      const q = filter.trim().toLowerCase();
      shown = options().filter((o) => !q || o.text.toLowerCase().includes(q));
      active = q && shown.length ? 0 : -1;
      render();
    }
    function close() {
      list.hidden = true;
      input.setAttribute("aria-expanded", "false");
      input.value = selectedText(); // no match, show the chosen name again
    }
    function choose(o) {
      sel.value = o.value;
      sync();
      close();
      sel.dispatchEvent(new Event("change", { bubbles: true }));
    }

    input.addEventListener("focus", () => { input.select(); open(""); });
    input.addEventListener("click", () => { if (list.hidden) open(""); });
    input.addEventListener("input", () => open(input.value));
    input.addEventListener("blur", close);
    input.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        if (list.hidden) return open("");
        if (!shown.length) return;
        active = (active + (e.key === "ArrowDown" ? 1 : -1) + shown.length) % shown.length;
        render();
      } else if (e.key === "Enter") {
        if (!list.hidden) { e.preventDefault(); if (shown[active]) choose(shown[active]); }
      } else if (e.key === "Escape") {
        close();
      }
    });
    new MutationObserver(sync).observe(sel, { childList: true, attributes: true, attributeFilter: ["disabled"] });
    sync();
  }
  searchable(dist);
  searchable(uc);

  // add cnic dashes while typing
  $$('input[name$="_cnic"]').forEach((el) => {
    el.addEventListener("input", () => {
      const d = el.value.replace(/\D/g, "").slice(0, 13);
      el.value = d.length > 12 ? `${d.slice(0, 5)}-${d.slice(5, 12)}-${d.slice(12)}`
        : d.length > 5 ? `${d.slice(0, 5)}-${d.slice(5)}` : d;
      el.setCustomValidity(d.length === 13 ? "" : "CNIC must have exactly 13 digits.");
    });
  });

  // date checks and ages
  const marriage = $("#marriage_date"), registration = $("#registration_date");
  function ageOn(dob, day) {
    let a = day.getFullYear() - dob.getFullYear();
    if (day.getMonth() < dob.getMonth() || (day.getMonth() === dob.getMonth() && day.getDate() < dob.getDate())) a--;
    return a;
  }
  function checkDates() {
    registration.min = marriage.value || "1900-01-01";
    registration.setCustomValidity(marriage.value && registration.value && registration.value < marriage.value
      ? "Registration date cannot be before the marriage date." : "");
    $$("[data-age-for]").forEach((p) => {
      const dob = $("#" + p.dataset.ageFor).value;
      p.textContent = dob && marriage.value
        ? `Age on the marriage date: ${ageOn(new Date(dob), new Date(marriage.value))}` : "";
    });
  }
  [marriage, registration, $("#bride_dob"), $("#groom_dob")].forEach((el) => el.addEventListener("change", checkDates));
  checkDates();

  // permission only if the groom is already married
  const permBlock = $("#permission-block");
  function togglePermission() {
    const yes = $('input[name="groom_already_married"]:checked')?.value === "yes";
    permBlock.hidden = !yes;
    $$("input", permBlock).forEach((i) => { i.disabled = !yes; });
    const permYes = $('input[name="second_marriage_permission"]:checked')?.value === "yes";
    $("#permission_reference").required = yes && permYes;
  }
  $$('input[name="groom_already_married"], input[name="second_marriage_permission"]')
    .forEach((el) => el.addEventListener("change", togglePermission));
  togglePermission();

  // mahr, deferred is total minus paid
  const total = $("#mahr_total"), paid = $("#mahr_paid"), deferred = $("#mahr_deferred");
  const terms = $("#deferred_terms");
  function checkMahr() {
    const t = parseFloat(total.value), p = parseFloat(paid.value);
    paid.setCustomValidity(!isNaN(t) && !isNaN(p) && p > t ? "Mahr paid cannot be more than the total mahr." : "");
    const d = !isNaN(t) && !isNaN(p) && p <= t ? Math.round((t - p) * 100) / 100 : null;
    deferred.textContent = d === null ? "—" : money(d);
    terms.required = !!d;
    const sum = $$(".item-value").reduce((s, el) => s + (parseFloat(el.value) || 0), 0);
    const sumEl = $("#items-sum");
    sumEl.textContent = sum || !isNaN(t) ? `Items add up to ${money(sum)}` + (!isNaN(t) ? ` of ${money(t)}` : "") : "";
    sumEl.classList.toggle("mismatch", !isNaN(t) && Math.abs(sum - t) > 0.004);
  }
  form.addEventListener("input", (e) => { if (e.target.matches("#mahr_total, #mahr_paid, .item-value")) checkMahr(); });
  checkMahr();

  // mahr item rows
  const rows = $("#item-rows");
  function setupRow(tr) {
    const type = $('select[name="item_type"]', tr);
    const sync = () => {
      const gold = $(".only-gold", tr), prop = $(".only-property", tr);
      // read-only so every row still sends all columns
      gold.readOnly = type.value !== "gold"; gold.required = type.value === "gold";
      prop.readOnly = type.value !== "property"; prop.required = type.value === "property";
      gold.tabIndex = gold.readOnly ? -1 : 0;
      prop.tabIndex = prop.readOnly ? -1 : 0;
      if (gold.readOnly) gold.value = "";
      if (prop.readOnly) prop.value = "";
    };
    type.addEventListener("change", sync);
    sync();
    $(".remove-item", tr).addEventListener("click", () => {
      if ($$(".item-row", rows).length > 1) tr.remove(); else $$("input, select", tr).forEach((i) => (i.value = ""));
      checkMahr();
    });
  }
  $$(".item-row", rows).forEach(setupRow);
  $("#add-item").addEventListener("click", () => {
    rows.appendChild($("#item-template").content.cloneNode(true));
    setupRow(rows.lastElementChild);
  });

  // show one step at a time
  const panels = $$(".step-panel");
  const links = $$(".steps .step");
  const back = $("#step-back"), next = $("#step-next"), save = $("#step-save"), count = $("#step-count");
  const last = panels.length - 1;
  let cur = 0;
  form.classList.add("is-wizard");

  const fields = (panel) => $$("input, select, textarea", panel)
    .filter((el) => el.willValidate && !el.disabled);
  const firstInvalid = (panel) => fields(panel).find((el) => !el.checkValidity());

  function mark(i, state) {  // "done", "error" or ""
    const a = links[i];
    a.classList.toggle("is-done", state === "done");
    a.classList.toggle("has-error", state === "error");
    $(".step-state", a).textContent = state === "done" ? " (complete)" : state === "error" ? " (needs fixing)" : "";
  }
  function show(i, moveFocus) {
    cur = Math.max(0, Math.min(last, i));
    panels.forEach((p, j) => { p.hidden = j !== cur; });
    links.forEach((a, j) => {
      if (j === cur) a.setAttribute("aria-current", "step"); else a.removeAttribute("aria-current");
    });
    back.hidden = cur === 0;
    next.hidden = cur === last;
    save.hidden = cur !== last;
    count.textContent = `Step ${cur + 1} of ${panels.length}`;
    if (moveFocus) {
      const top = $(".wizard").getBoundingClientRect().top;
      if (top < 0) window.scrollBy({ top, behavior: "smooth" });
      $("h2", panels[cur]).focus({ preventScroll: true });
    }
  }
  function tryNext() {
    const bad = firstInvalid(panels[cur]);
    if (bad) { mark(cur, "error"); bad.reportValidity(); return; }
    mark(cur, "done");
    show(cur + 1, true);
  }

  next.addEventListener("click", tryNext);
  back.addEventListener("click", () => show(cur - 1, true));
  links.forEach((a, j) => a.addEventListener("click", (e) => {
    e.preventDefault();
    if (j > cur && !firstInvalid(panels[cur])) mark(cur, "done");
    show(j, true);
  }));
  // enter goes to the next step
  form.addEventListener("keydown", (e) => {
    if (e.key !== "Enter" || e.target.matches("textarea, button, [role=combobox]")) return;
    if (cur < last) { e.preventDefault(); tryNext(); }
  });

  // on save, open the first step with a problem
  form.addEventListener("submit", (e) => {
    const i = panels.findIndex((p) => firstInvalid(p));
    if (i === -1) return;
    e.preventDefault();
    mark(i, "error");
    show(i, true);
    firstInvalid(panels[i]).reportValidity();
  });

  // start on an error step, the url step, or step 1
  const flagged = panels.map((p) => !!$(".has-error, .error", p));
  flagged.forEach((f, j) => { if (f) mark(j, "error"); });
  const fromHash = panels.findIndex((p) => "#" + p.id === location.hash);
  show(flagged.includes(true) ? flagged.indexOf(true) : Math.max(0, fromHash), false);
})();

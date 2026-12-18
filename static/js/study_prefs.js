// A study page checkbox remembered in this browser (localStorage), e.g. "Always show reading".
// Until it's been saved, the box starts as the page sets it. A page that ticks it by default
// (the free trial, so kanji come with readings) saves that tick, so the setting carries on
// into the account's first real session instead of resetting.
(function () {
  function bindPref(box, key, onChange, storage) {
    try {
      const saved = storage.getItem(key);
      box.checked = saved === null ? box.defaultChecked : saved === "1";
      if (saved === null && box.defaultChecked) storage.setItem(key, "1");
    } catch (e) {}
    box.addEventListener("change", () => {
      try { storage.setItem(key, box.checked ? "1" : "0"); } catch (e) {}
      onChange();
    });
  }

  const api = { bindPref };
  if (typeof module !== "undefined") module.exports = api;
  else window.studyPrefs = api;
})();

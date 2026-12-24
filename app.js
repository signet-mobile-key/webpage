(function () {
  "use strict";

  var root = document.documentElement;
  root.classList.add("js");

  var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* Mobile navigation */
  var toggle = document.querySelector(".nav-toggle");
  var nav = document.getElementById("site-nav");
  if (toggle && nav) {
    toggle.addEventListener("click", function () {
      var open = nav.classList.toggle("open");
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
    });
    nav.addEventListener("click", function (event) {
      if (event.target && event.target.closest("a")) {
        nav.classList.remove("open");
        toggle.setAttribute("aria-expanded", "false");
      }
    });
  }

  /* Subtle header elevation once the page scrolls */
  var header = document.querySelector(".site-header");
  if (header) {
    var updateHeader = function () {
      header.classList.toggle("scrolled", window.scrollY > 8);
    };
    window.addEventListener("scroll", updateHeader, { passive: true });
    updateHeader();
  }

  /* Active section in the primary nav */
  var navLinks = Array.prototype.slice.call(document.querySelectorAll(".site-nav a[href^='#']"));
  var sectionMap = {};
  var sections = [];
  navLinks.forEach(function (link) {
    var id = link.getAttribute("href").slice(1);
    var section = document.getElementById(id);
    if (section) {
      sectionMap[id] = link;
      sections.push(section);
    }
  });
  if (sections.length && "IntersectionObserver" in window) {
    var navObserver = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        navLinks.forEach(function (link) { link.classList.remove("is-active"); });
        var active = sectionMap[entry.target.id];
        if (active) active.classList.add("is-active");
      });
    }, { rootMargin: "-42% 0px -52% 0px", threshold: 0 });
    sections.forEach(function (section) { navObserver.observe(section); });
  }

  /* Gentle scroll reveal for sections, cards and line figures */
  var revealTargets = document.querySelectorAll(
    ".section-head, .feature-grid, .image-card, .render-gallery, .render-card, .line-figure, .motion-plate, .fit-card, .split > *, .steps, .callout, .card, .flash-panel"
  );
  Array.prototype.forEach.call(revealTargets, function (el) { el.classList.add("reveal"); });
  if (reduceMotion || !("IntersectionObserver" in window)) {
    Array.prototype.forEach.call(revealTargets, function (el) { el.classList.add("is-visible"); });
  } else {
    var revealObserver = new IntersectionObserver(function (entries, observer) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        entry.target.classList.add("is-visible");
        observer.unobserve(entry.target);
      });
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.06 });
    Array.prototype.forEach.call(revealTargets, function (el) {
      var rect = el.getBoundingClientRect();
      if (rect.top < window.innerHeight * 0.92) {
        el.classList.add("is-visible");
      } else {
        revealObserver.observe(el);
      }
    });
  }

  /*
   * Simulated round-display glyphs.
   * The 32x32 masks below are copied from the Signet One firmware glyph set
   * (components/signet_ui/glyphs/masks): gear, power, wifi, touch, update and
   * check. They are sampled into a 16x16 dot grid and drawn as dots in
   * the current ink/accent palette, echoing the device's 512-dot display.
   */
  var GLYPHS = {
    gear: [
      "................................",
      "................................",
      "...............##...............",
      "..............###...............",
      ".............#####..............",
      ".............######.............",
      "......####################......",
      "......####################......",
      "......####################......",
      "......####################......",
      "......####################......",
      "......########....########......",
      "......#######.......######......",
      ".....#######...##...#######.....",
      "....#######...####...########...",
      "..#########..######..#########..",
      "..#########..######..#########..",
      "...########...####...########...",
      ".....#######...##....#######....",
      "......######........######......",
      "......########.....#######......",
      "......####################......",
      "......####################......",
      "......####################......",
      "......####################......",
      "......####################......",
      ".............#######............",
      "..............#####.............",
      "..............####..............",
      "...............##...............",
      "................................",
      "................................"
    ],
    power: [
      "................................",
      "................................",
      "...............##...............",
      "..............####..............",
      "..............####..............",
      "..............####..............",
      "..............####..............",
      "..............####..............",
      "..............####..............",
      "..............####..............",
      "..........##..####..##..........",
      ".........###..####..###.........",
      "........#####.####.#####........",
      "........#####.####..#####.......",
      ".......#####..####..#####.......",
      ".......####..........####.......",
      ".......####..........####.......",
      ".......####..........####.......",
      ".......####..........####.......",
      ".......#####.........####.......",
      "........####........#####.......",
      "........######.....#####........",
      ".........###############........",
      "..........#############.........",
      "...........###########..........",
      "............########............",
      "................................",
      "................................",
      "................................",
      "................................",
      "................................",
      "................................"
    ],
    wifi: [
      "................................",
      "................................",
      "................................",
      "...........##########...........",
      ".........###############........",
      ".......###################......",
      ".....########.......#######.....",
      "....#####..............#####....",
      "...#####.................####...",
      "...###......########......###...",
      "....#.....############.....#....",
      "........################........",
      ".......######......######.......",
      ".......####..........####.......",
      "........##.............#........",
      ".............######.............",
      "............#########...........",
      "...........##########...........",
      "............##....##............",
      "................................",
      "................................",
      "...............###..............",
      "..............#####.............",
      ".............######.............",
      "..............#####.............",
      "..............####..............",
      "................................",
      "................................",
      "................................",
      "................................",
      "................................",
      "................................"
    ],
    touch: [
      "...............###..............",
      "............###...###...........",
      "...........#.........#..........",
      "..........#...#####...#.........",
      ".........#..##.....##..#........",
      "........#..##.......##..#.......",
      "........#..#....#....#..#.......",
      "........#.#...#####...#.#.......",
      ".......#..#...#####...#..#......",
      ".......#..#..#######..#..#......",
      "..............#####.............",
      "..............#####.............",
      "..............####..............",
      "..............####..............",
      "..............####..............",
      "..............####..............",
      "..............####..............",
      ".............#######............",
      "............#########...........",
      "............#########...........",
      "............#########...........",
      "...........###########..........",
      "...........###########..........",
      "...........###########..........",
      "...........###########..........",
      "...........###########..........",
      "...........###########..........",
      "...........###########..........",
      "...........###########..........",
      "................................",
      "................................",
      "................................"
    ],
    update: [
      "................................",
      "................................",
      "................................",
      "..............####..............",
      "..............####..............",
      "..............####..............",
      "..............####..............",
      "..............####..............",
      "..............####..............",
      "..............####..............",
      "..............####..............",
      "..............####..............",
      "..............####..............",
      "..............####..............",
      "........################........",
      ".........##############.........",
      "..........############..........",
      "...........##########...........",
      "............########............",
      ".............######.............",
      "..............####..............",
      "...............##...............",
      "................................",
      "................................",
      ".....###................###.....",
      ".....###................###.....",
      ".....######################.....",
      ".....######################.....",
      ".....######################.....",
      "................................",
      "................................",
      "................................"
    ],
    check: [
      "................................",
      "................................",
      "................................",
      "................................",
      "................................",
      "................................",
      ".........................##.....",
      "........................#####...",
      "........................######..",
      ".......................######...",
      "......................######....",
      ".....................#######....",
      "....................#######.....",
      "...................#######......",
      "...................######.......",
      "..................######........",
      "......##.........######.........",
      ".....####.......#######.........",
      "....######.....#######..........",
      "....#######...#######...........",
      ".....#######..######............",
      "......#############.............",
      ".......###########..............",
      "........##########..............",
      ".........########...............",
      "..........######................",
      "...........####.................",
      ".............#..................",
      "................................",
      "................................",
      "................................",
      "................................"
    ]
  };

  function readVar(name, fallback) {
    var value = window.getComputedStyle(root).getPropertyValue(name);
    return (value && value.trim()) || fallback;
  }

  function hashPoint(x, y) {
    var h = (x * 374761393 + y * 668265263) | 0;
    h = (h ^ (h >>> 13)) * 1274126177;
    h = h ^ (h >>> 16);
    return h >>> 0;
  }

  function glyphPoints(rows) {
    var points = [];
    for (var gy = 0; gy < 16; gy++) {
      for (var gx = 0; gx < 16; gx++) {
        var filled = false;
        for (var dy = 0; dy < 2 && !filled; dy++) {
          var row = rows[gy * 2 + dy];
          for (var dx = 0; dx < 2; dx++) {
            if (row.charAt(gx * 2 + dx) === "#") {
              filled = true;
              break;
            }
          }
        }
        if (filled) points.push([gx, gy]);
      }
    }
    return points;
  }

  function drawGlyph(canvas) {
    var rows = GLYPHS[canvas.getAttribute("data-glyph")];
    if (!rows) return;
    var ctx = canvas.getContext && canvas.getContext("2d");
    if (!ctx) return;

    var ink = readVar("--ink", "#10191f");
    var accent = readVar("--accent", "#17618f");
    var size = canvas.width || 128;
    var points = glyphPoints(rows);
    if (!points.length) return;

    var minX = 16, maxX = -1, minY = 16, maxY = -1;
    points.forEach(function (pt) {
      if (pt[0] < minX) minX = pt[0];
      if (pt[0] > maxX) maxX = pt[0];
      if (pt[1] < minY) minY = pt[1];
      if (pt[1] > maxY) maxY = pt[1];
    });
    var cols = maxX - minX + 1;
    var rowsSpan = maxY - minY + 1;
    var cell = (size * 0.74) / Math.max(cols, rowsSpan);
    var originX = (size - cols * cell) / 2 - minX * cell;
    var originY = (size - rowsSpan * cell) / 2 - minY * cell;

    ctx.clearRect(0, 0, size, size);
    ctx.save();
    ctx.beginPath();
    ctx.arc(size / 2, size / 2, size * 0.48, 0, Math.PI * 2);
    ctx.clip();

    for (var i = 0; i < points.length; i++) {
      var gx = points[i][0];
      var gy = points[i][1];
      var h = hashPoint(gx, gy);
      var jx = (((h & 255) / 255) - 0.5) * cell * 0.16;
      var jy = ((((h >>> 8) & 255) / 255) - 0.5) * cell * 0.16;
      var r = cell * (0.28 + (((h >>> 16) & 255) / 255) * 0.12);
      var isAccent = (h % 13) === 0;
      ctx.beginPath();
      ctx.arc(
        originX + (gx + 0.5) * cell + jx,
        originY + (gy + 0.5) * cell + jy,
        r,
        0,
        Math.PI * 2
      );
      ctx.fillStyle = isAccent ? accent : ink;
      ctx.globalAlpha = isAccent ? 0.95 : 0.8 + (((h >>> 24) & 255) / 255) * 0.18;
      ctx.fill();
    }
    ctx.restore();
  }

  Array.prototype.forEach.call(document.querySelectorAll(".glyph-canvas[data-glyph]"), drawGlyph);

  /* Product render loops: hero turntable and optional exploded view */
  var heroLoop = document.querySelector("[data-hero-loop]");
  if (heroLoop && !reduceMotion) {
    var heroVideo = heroLoop.querySelector("video");
    var heroToggle = heroLoop.querySelector(".media-toggle");
    if (heroVideo && heroToggle) {
      var heroStarted = false;
      var failHero = function () {
        heroStarted = false;
        heroLoop.classList.remove("is-video");
        heroToggle.hidden = true;
      };
      var startHero = function () {
        if (heroStarted) return;
        heroStarted = true;
        heroLoop.classList.add("is-video");
        var attempt = heroVideo.play();
        if (attempt && attempt.then) {
          attempt.then(function () {
            if (heroStarted) heroToggle.hidden = false;
          }).catch(failHero);
        } else {
          heroToggle.hidden = false;
        }
      };
      startHero();
      heroVideo.addEventListener("error", failHero);
      heroToggle.addEventListener("click", function () {
        if (heroVideo.paused) {
          var resume = heroVideo.play();
          var markPlaying = function () {
            heroToggle.textContent = "Pause rotation";
            heroToggle.setAttribute("aria-label", "Pause turntable rotation");
          };
          if (resume && resume.then) resume.then(markPlaying).catch(failHero);
          else markPlaying();
        } else {
          heroVideo.pause();
          heroToggle.textContent = "Play rotation";
          heroToggle.setAttribute("aria-label", "Play turntable rotation");
        }
      });
    }
  }

  Array.prototype.forEach.call(document.querySelectorAll("[data-motion-player]"), function (player) {
    var video = player.querySelector("video");
    var button = player.querySelector(".motion-toggle");
    if (!video || !button) return;
    if (reduceMotion) {
      button.hidden = true;
      return;
    }
    button.hidden = false;
    var syncPlayer = function () {
      var playing = !video.paused && !video.ended;
      player.classList.toggle("is-playing", playing);
      button.textContent = playing ? "Pause exploded view" : "Play exploded view";
      button.setAttribute("aria-label", playing ? "Pause exploded assembly animation" : "Play exploded assembly animation");
    };
    var stopPlayer = function () {
      player.classList.remove("has-video");
      button.hidden = true;
    };
    button.addEventListener("click", function () {
      if (video.paused) {
        player.classList.add("has-video");
        var attempt = video.play();
        if (attempt && attempt.catch) attempt.catch(stopPlayer);
      } else {
        video.pause();
      }
    });
    video.addEventListener("play", syncPlayer);
    video.addEventListener("pause", syncPlayer);
    video.addEventListener("ended", syncPlayer);
    video.addEventListener("error", stopPlayer);
    syncPlayer();
  });

  /* Copy-to-clipboard buttons */
  var copyButtons = document.querySelectorAll(".copy-button[data-copy]");
  copyButtons.forEach(function (button) {
    button.addEventListener("click", function () {
      var target = document.getElementById(button.getAttribute("data-copy"));
      if (!target) return;
      var text = target.textContent || "";
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(function () {
          var old = button.textContent;
          button.textContent = "Copied";
          window.setTimeout(function () { button.textContent = old; }, 1600);
        }).catch(function () {});
      }
    });
  });
})();

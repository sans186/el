/* ========================================
   Comet Impact · Explosion Transition
   No tail line — glowing sphere → impact → radial light scatter
   Total: ~2.7s
   ======================================== */

function triggerMeteorTransition(targetUrl) {
  /* ── Accessibility ── */
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    window.location.href = targetUrl;
    return;
  }

  var vw = window.innerWidth;
  var vh = window.innerHeight;

  /* ── Impact point: screen center ── */
  var impactX = vw / 2;
  var impactY = vh / 2;

  /* Comet starts outside top-right, flies toward impact point */
  var startX = vw + 100;
  var startY = -100;

  var dx = impactX - startX;
  var dy = impactY - startY;

  /* ── Stage ── */
  var stage = document.createElement('div');
  stage.className = 'comet-stage';
  document.body.appendChild(stage);

  /* ═══════════════════════════════════════════
     PHASE 1: Comet descent  (0 – 1700ms)
     Pure glowing sphere, no tail line
     Decelerates as it approaches impact
     ═══════════════════════════════════════════ */

  var comet = document.createElement('div');
  comet.className = 'comet-body';
  comet.style.cssText =
    'left:' + startX + 'px;top:' + startY + 'px;' +
    'width:150px;height:150px;margin-left:-75px;margin-top:-75px;';

  var core = document.createElement('div');
  core.className = 'comet-body-core';
  comet.appendChild(core);

  var innerGlow = document.createElement('div');
  innerGlow.className = 'comet-body-inner';
  comet.appendChild(innerGlow);

  var outerAura = document.createElement('div');
  outerAura.className = 'comet-body-aura';
  comet.appendChild(outerAura);

  stage.appendChild(comet);

  /* Comet flight: decelerating toward impact (cubic-bezier simulates gravity pull) */
  var FLIGHT_MS = 1600;
  var cometAnim = comet.animate([
    { transform: 'translate(0px, 0px)',           opacity: 0,   offset: 0 },
    { transform: 'translate(0px, 0px)',           opacity: 1,   offset: 0.04 },
    { transform: 'translate(' + (dx * 0.35) + 'px, ' + (dy * 0.35) + 'px)', opacity: 1, offset: 0.25 },
    { transform: 'translate(' + (dx * 0.65) + 'px, ' + (dy * 0.65) + 'px)', opacity: 1, offset: 0.55 },
    { transform: 'translate(' + (dx * 0.88) + 'px, ' + (dy * 0.88) + 'px)', opacity: 1, offset: 0.82 },
    { transform: 'translate(' + dx + 'px, ' + dy + 'px)',           opacity: 1, offset: 1 }
  ], {
    duration: FLIGHT_MS,
    easing: 'cubic-bezier(0.42, 0, 0.58, 1)',
    fill: 'forwards'
  });

  /* ── Spark dots behind comet (NOT a line — discrete glowing dots) ── */
  var sparkInterval = setInterval(function () {
    var progress = Math.min(cometAnim.currentTime / FLIGHT_MS, 1);
    if (progress >= 0.95) { clearInterval(sparkInterval); return; }

    var cx = startX + dx * progress;
    var cy = startY + dy * progress;

    // Spawn behind the comet at random offsets
    var behindAngle = Math.atan2(dy, dx) + Math.PI;
    var behindDist = 20 + Math.random() * 80;
    var sx = cx + Math.cos(behindAngle) * behindDist + (Math.random() - 0.5) * 40;
    var sy = cy + Math.sin(behindAngle) * behindDist + (Math.random() - 0.5) * 40;

    var spark = document.createElement('div');
    spark.className = 'comet-spark';
    var size = 1 + Math.random() * 2.5;
    var r = Math.random();
    var color = r < 0.3 ? '224, 247, 250' : r < 0.6 ? '79, 195, 247' : '124, 77, 255';
    var alpha = 0.4 + Math.random() * 0.5;
    spark.style.cssText =
      'left:' + sx + 'px;top:' + sy + 'px;' +
      'width:' + size + 'px;height:' + size + 'px;' +
      'background:rgba(' + color + ',' + alpha + ');' +
      'box-shadow:0 0 ' + (size * 2) + 'px ' + size + 'px rgba(' + color + ',' + (alpha * 0.6) + ');';
    stage.appendChild(spark);

    var driftX = (Math.random() - 0.5) * 50;
    var driftY = (Math.random() - 0.5) * 50;
    spark.animate([
      { opacity: alpha, transform: 'translate(0, 0) scale(1)' },
      { opacity: 0, transform: 'translate(' + driftX + 'px, ' + driftY + 'px) scale(0.1)' }
    ], {
      duration: 350 + Math.random() * 500,
      easing: 'cubic-bezier(0.25, 0, 0.75, 1)',
      fill: 'forwards'
    }).finished.then(function () { spark.remove(); }).catch(function () {});
  }, 40);

  /* ═══════════════════════════════════════════
     PHASE 2: Impact → Explosion  (1700 – 2300ms)
     Flash + shockwave + debris burst
     ═══════════════════════════════════════════ */

  cometAnim.finished.then(function () {
    clearInterval(sparkInterval);
    comet.remove();

    /* ── Screen shake ── */
    document.body.classList.add('comet-shake');
    setTimeout(function () { document.body.classList.remove('comet-shake'); }, 260);

    /* ── Impact flash ── */
    var flash = document.createElement('div');
    flash.className = 'impact-flash';
    flash.style.cssText = 'top:' + impactY + 'px;left:' + impactX + 'px;';
    document.body.appendChild(flash);

    flash.animate([
      { opacity: 0, transform: 'translate(-50%, -50%) scale(0)', offset: 0 },
      { opacity: 1, transform: 'translate(-50%, -50%) scale(1.8)', offset: 0.12 },
      { opacity: 0.7, transform: 'translate(-50%, -50%) scale(2.5)', offset: 0.3 },
      { opacity: 0, transform: 'translate(-50%, -50%) scale(4)', offset: 1 }
    ], {
      duration: 700,
      easing: 'cubic-bezier(0.25, 0, 0.75, 1)',
      fill: 'forwards'
    }).finished.then(function () { flash.remove(); }).catch(function () {});

    /* ── Shockwave ring ── */
    var ring1 = document.createElement('div');
    ring1.className = 'impact-ring';
    ring1.style.cssText = 'top:' + impactY + 'px;left:' + impactX + 'px;';
    document.body.appendChild(ring1);

    ring1.animate([
      { opacity: 0, transform: 'translate(-50%, -50%) scale(0)', offset: 0 },
      { opacity: 0.9, transform: 'translate(-50%, -50%) scale(1)', offset: 0.15 },
      { opacity: 0.4, transform: 'translate(-50%, -50%) scale(4)', offset: 0.5 },
      { opacity: 0, transform: 'translate(-50%, -50%) scale(8)', offset: 1 }
    ], {
      duration: 800,
      easing: 'cubic-bezier(0.25, 0, 0.75, 1)',
      fill: 'forwards'
    }).finished.then(function () { ring1.remove(); }).catch(function () {});

    /* Second ring, slightly delayed */
    var ring2 = document.createElement('div');
    ring2.className = 'impact-ring';
    ring2.style.cssText = 'top:' + impactY + 'px;left:' + impactX + 'px;border-width:1px;';
    document.body.appendChild(ring2);

    setTimeout(function () {
      ring2.animate([
        { opacity: 0, transform: 'translate(-50%, -50%) scale(0)', offset: 0 },
        { opacity: 0.7, transform: 'translate(-50%, -50%) scale(1.5)', offset: 0.2 },
        { opacity: 0.2, transform: 'translate(-50%, -50%) scale(5)', offset: 0.55 },
        { opacity: 0, transform: 'translate(-50%, -50%) scale(10)', offset: 1 }
      ], {
        duration: 700,
        easing: 'cubic-bezier(0.25, 0, 0.75, 1)',
        fill: 'forwards'
      }).finished.then(function () { ring2.remove(); }).catch(function () {});
    }, 100);

    /* ── Explosion debris: burst outward from impact ── */
    var particleCount = 50;
    for (var i = 0; i < particleCount; i++) {
      var angle = Math.random() * Math.PI * 2;
      var distance = 80 + Math.random() * 500;
      var px = impactX + Math.cos(angle) * distance;
      var py = impactY + Math.sin(angle) * distance;

      var p = document.createElement('div');
      p.className = 'explosion-particle';
      var pSize = 1.5 + Math.random() * 4;
      var rnd = Math.random();
      var pColor = rnd < 0.3 ? '255, 255, 255' : rnd < 0.55 ? '224, 247, 250' : rnd < 0.78 ? '79, 195, 247' : '124, 77, 255';
      p.style.cssText =
        'left:' + impactX + 'px;top:' + impactY + 'px;' +
        'width:' + pSize + 'px;height:' + pSize + 'px;' +
        'background:rgba(' + pColor + ',0.9);' +
        'box-shadow:0 0 ' + (pSize * 3) + 'px ' + (pSize * 1.5) + 'px rgba(' + pColor + ',0.6);';
      document.body.appendChild(p);

      var peakDist = distance * 0.6;
      var peakX = Math.cos(angle) * peakDist;
      var peakY = Math.sin(angle) * peakDist;
      var finalX = Math.cos(angle) * distance;
      var finalY = Math.sin(angle) * distance + (15 + Math.random() * 25); // gravity arc

      p.animate([
        { opacity: 0, transform: 'translate(0, 0) scale(0.3)', offset: 0 },
        { opacity: 1, transform: 'translate(' + peakX + 'px, ' + peakY + 'px) scale(1)', offset: 0.45 },
        { opacity: 0.3, transform: 'translate(' + finalX + 'px, ' + finalY + 'px) scale(0.4)', offset: 0.8 },
        { opacity: 0, transform: 'translate(' + finalX + 'px, ' + finalY + 'px) scale(0.05)', offset: 1 }
      ], {
        duration: 700 + Math.random() * 900,
        delay: Math.random() * 150,
        easing: 'cubic-bezier(0.25, 0, 0.75, 1)',
        fill: 'forwards'
      }).finished.then(function () { p.remove(); }).catch(function () {});
    }

    /* ═══════════════════════════════════════════
       PHASE 3: Radial light scatter  (1900 – 2500ms)
       White light expands from impact point
       ═══════════════════════════════════════════ */

    setTimeout(function () {
      var maxDim = Math.max(vw, vh);
      var lightSize = maxDim * 3;

      var light = document.createElement('div');
      light.className = 'radial-light';
      light.style.cssText =
        'top:' + impactY + 'px;left:' + impactX + 'px;' +
        'width:' + lightSize + 'px;height:' + lightSize + 'px;' +
        'margin-left:' + (-lightSize / 2) + 'px;' +
        'margin-top:' + (-lightSize / 2) + 'px;';
      document.body.appendChild(light);

      light.animate([
        { opacity: 0, transform: 'scale(0)', offset: 0 },
        { opacity: 0.9, transform: 'scale(0.12)', offset: 0.15 },
        { opacity: 1, transform: 'scale(1)', offset: 1 }
      ], {
        duration: 700,
        easing: 'cubic-bezier(0.33, 0, 0.67, 1)',
        fill: 'forwards'
      }).finished.then(function () {
        /* Final whiteout → navigate */
        var whiteout = document.createElement('div');
        whiteout.className = 'whiteout';
        document.body.appendChild(whiteout);

        whiteout.animate([
          { opacity: 0 }, { opacity: 1 }
        ], {
          duration: 250,
          easing: 'ease-in',
          fill: 'forwards'
        }).finished.then(function () {
          window.location.href = targetUrl;
        }).catch(function () {
          window.location.href = targetUrl;
        });
      }).catch(function () {
        window.location.href = targetUrl;
      });
    }, 250); // slight delay after impact for debris to start flying
  }).catch(function () {
    window.location.href = targetUrl;
  });
}

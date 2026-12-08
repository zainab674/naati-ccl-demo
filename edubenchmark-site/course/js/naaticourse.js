/*
 * NAATI CCL course page (edubenchmark.com/course/naati). Needs jQuery, which the site already loads.
 * Runs on window load, because the site loads jQuery at the bottom of the page, after this content.
 *
 * 1. Rows that open and close (same behaviour as /course/oet).
 * 2. Sticky jump bar, and jump links that land below it.
 * 3. Live prices: reads the plans from the NAATI app so prices changed in its admin show here too.
 *    The app address comes from <div id="naati-course" data-naati-app="...">. If the app can't be reached, the
 *    text already in the page stays (e.g. "See price at sign-up"), so nothing breaks.
 */
window.addEventListener('load', function () {
  var $ = window.jQuery;
  if (!$) return;
  var $page = $('#naati-course');
  if (!$page.length) return;

  // 1. Accordion. .off() first: if the page template also has the OET page's accordion script, the rows would
  //    otherwise open and immediately close again.
  $page.find('.accordion').each(function () {
    var $accordion = $(this);
    $accordion.find('.accordion-head').off('click').on('click', function () {
      $(this).parent().find('.accordion-head').removeClass('open closea');
      $(this).removeClass('open').addClass('closea');
      $accordion.find('.accordion-body').slideUp();
      if (!$(this).next().is(':visible')) {
        $(this).removeClass('closea').addClass('open');
        $(this).next().slideDown();
      }
    });
  });

  // 2. Sticky bar (#crstickey) and the site header (#headerEdubenchmarkStickey, if present). While fixed they leave
  //    the page flow, so the body keeps their height as padding; otherwise the content jumps when they stick.
  var $bar = $('#crstickey');
  var $header = $('#headerEdubenchmarkStickey');
  var stuck = null;
  $(window).on('scroll.naati', function () {
    var down = $(window).scrollTop() > 80;
    if (down === stuck) return;
    stuck = down;
    var room = ($header.outerHeight() || 0) + ($bar.outerHeight() || 0);
    $bar.css({ position: down ? 'fixed' : 'relative' }).toggleClass('stickey_oetcourse', down);
    $header.toggleClass('stickey_header', down);
    $('body').css('padding-top', down ? room : '');
  }).trigger('scroll.naati');

  // Jump links (Courses / Features / FAQ / PRICING) land just below the header and bar.
  $page.find('a[href^="#"]').on('click', function (e) {
    var $target = $($(this).attr('href'));
    if (!$target.length) return;
    e.preventDefault();
    var top = function () { return $target.offset().top - ($header.outerHeight() || 0) - ($bar.outerHeight() || 0) - 10; };
    $('html, body').stop().animate({ scrollTop: top() }, 300, function () { $(window).scrollTop(top()); });
    history.replaceState(null, '', $(this).attr('href'));
  });

  // 3. Live prices
  var app = String($page.data('naati-app') || '').replace(/\/$/, '');
  if (!app || !window.fetch) return;
  fetch(app + '/api/public/plans', { credentials: 'omit' })
    .then(function (r) { return r.ok ? r.json() : []; })
    .then(function (plans) {
      plans.forEach(function (plan) {
        var $card = $page.find('[data-naati-plan="' + plan.key + '"]');
        if (!$card.length) return;
        var $link = $card.find('[data-naati-signup]');
        if (plan.contact_only) {
          // Not sold online: point to the contact page instead of checkout.
          $card.find('[data-naati-price]').text('Contact us');
          $link.attr({ href: '/contact-us', target: null }).text('Contact Us');
        } else {
          if (plan.price_display) $card.find('[data-naati-price]').text(plan.price_display);
          $link.attr({ href: app + '/enrol/' + plan.key, target: '_blank', rel: 'noopener' }).text('Sign Up');
        }
      });
    })
    .catch(function () { /* keep the fallback text */ });
});

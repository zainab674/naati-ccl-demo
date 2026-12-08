<?php
/*
 * NAATI CCL course page content (edubenchmark.com/course/naati). Paste between the site's header and footer, on a
 * page built like /course/oet. Needs jQuery (already on the site) and /course/js/naaticourse.js (loaded at the end).
 *
 * The only setting: where the NAATI app runs. Sign-up, checkout and live prices all point there.
 */
$naatiApp = 'https://naati.edubenchmark.com'; // or 'https://edubenchmark.com/naati'
?>
<div id="naati-course" data-naati-app="<?= htmlspecialchars($naatiApp) ?>">
<div class="class-traning oet-writing-correction header_title_bg blue_color_h">
<div class="container">
<h1>NAATI CCL COURSE &amp; MOCK TESTS</h1>
</div>
</div>
<div id="crstickey" class="class-traning oet-writing-correction header_title_bg grayy_color_h">
<div class="container text-center">
<ul class="quickPriceSection">
<li><a href="#pricetable">Courses</a></li>
<li><a href="#features">Features</a></li>
<li><a href="#faq">FAQ</a></li>
</ul>
</div>
</div>

<div class="welcome_about">
<div class="container package-demoleft-right">
<div class="hut_block">
<div class="row">
<!--CTA-->
<div class="mainCTA">
<div class="imageCTA naati-cta-art" aria-hidden="true">
<!-- Sound-wave mark, in place of the ECG image on the OET page. Swap for an image if you prefer. -->
<svg viewBox="0 0 120 60" width="120" height="60" fill="none" stroke="#1f9a74" stroke-width="5" stroke-linecap="round">
<path d="M8 30v0M22 22v16M36 12v36M50 20v20M64 6v48M78 16v28M92 24v12M106 18v24"/>
</svg>
</div>
<div class="contentCTA">
<h2>NAATI CCL Practice with Benchmark!</h2>
<p>Practise real-format CCL dialogues in English and your community language, record after the chime, and see exactly where you lost marks.</p>
<p class="colred">Scored like the real test: 2 dialogues, 90 marks</p>
</div>
<div class="buttonCTA">
<a href="<?= $naatiApp ?>/signup">Try a Free Practice Dialogue!</a>
</div>
</div>
<!--CTA-->
</div>
<div class="row text-center">
<div class="delve">
<p>Prepare for the <strong>NAATI CCL</strong> (Credentialed Community Language) test with dialogues and mock tests in the official format. Every attempt is scored with feedback on each Meaning Unit, language quality and fluency, and the Coaching plan adds guidance from Benchmark Education teachers.</p>
</div>
</div>
<div class="row mrbtom" id="features">
<div class="accordion" id="comperhensive">

<div class="accordion-head"><h3><img src="https://edubenchmark.com/images/icon/course/icmocktest.png" alt="" width="40" height="40" class="img-responsive inlinebl"> The Real Test Flow</h3>
<div class="arrow down"></div>
</div>
<div class="accordion-body">
<div class="row packLeft">
<div class="col-md-12 contentServices">
Information pages, an equipment check, then one page per segment with a chime and automatic recording, like the NAATI practice test. Each mock test has two dialogues and is marked out of 90.
</div>
</div>
</div>

<div class="accordion-head"><h3><img src="https://edubenchmark.com/images/icon/course/detailed.png" alt="" width="40" height="40" class="img-responsive inlinebl"> Detailed, Explainable Scoring</h3>
<div class="arrow down"></div>
</div>
<div class="accordion-body">
<div class="row packLeft">
<div class="col-md-12 contentServices">
Each Meaning Unit is checked for omissions, insertions and distortions. Language quality and fluency are scored separately, so you can see why every point was deducted, with suggested versions for each segment.
</div>
</div>
</div>

<div class="accordion-head"><h3><img src="https://edubenchmark.com/images/icon/course/Check.png" alt="" width="40" height="40" class="img-responsive inlinebl"> Fluency Measured From Your Audio</h3>
<div class="arrow down"></div>
</div>
<div class="accordion-body">
<div class="row packLeft">
<div class="col-md-12 contentServices">
Start delays over 5 seconds and pauses over 3 seconds are measured from your recording, not guessed.
</div>
</div>
</div>

<div class="accordion-head"><h3><img src="https://edubenchmark.com/images/icon/course/Video-play.png" alt="" width="40" height="40" class="img-responsive inlinebl"> Courses That Build the Skills</h3>
<div class="arrow down"></div>
</div>
<div class="accordion-body">
<div class="row packLeft">
<div class="col-md-12 contentServices">
An introduction to the CCL test and exam preparation for your language, with video lessons and notes.
</div>
</div>
</div>

<div class="accordion-head"><h3><img src="https://edubenchmark.com/images/icon/course/chat.png" alt="" width="40" height="40" class="img-responsive inlinebl"> English &amp; Your Community Language</h3>
<div class="arrow down"></div>
</div>
<div class="accordion-body">
<div class="row packLeft">
<div class="col-md-12 contentServices">
Dialogues pair English with your community language, starting with Filipino (Tagalog). More languages are being added.
</div>
</div>
</div>

<div class="accordion-head"><h3><img src="https://edubenchmark.com/images/icon/course/Support.png" alt="" width="40" height="40" class="img-responsive inlinebl"> Recordings &amp; Transcripts</h3>
<div class="arrow down"></div>
</div>
<div class="accordion-body">
<div class="row packLeft">
<div class="col-md-12 contentServices">
Every attempt keeps your recording and its transcript, so you can listen back and compare with the suggested versions.
</div>
</div>
</div>

</div>
</div>
</div>
</div>
</div>

<!-- Price table. Prices are filled in from the NAATI app (/api/public/plans) by naaticourse.js, so changes made in
     the app's admin show here without editing this page. The text inside each price box is the fallback. -->
<div class="container" id="pricetable">
<div class="row">
<div class="listening-list listening-packages">
<div class="card height-auto full_width_c">
<div class="row package-list justify-content-center naati-packages">

<div class="col-lg-4 col-md-4 col-sm-4">
<div class="package-item new-package-item pack1">
<div class="package-header">
<div class="package-type">Free</div>
<div class="package-price"> $0 <span class="package-validity">/free account</span></div>
</div>
<div class="borderWrap"><div class="borderStyle borderFirst"></div></div>
<div class="package-items"><div class="col-right"><p>Introduction to the CCL course</p></div></div>
<div class="package-items"><div class="col-right"><p>A free practice dialogue</p></div></div>
<div class="package-items borderNoneLast"><div class="col-right"><p>No payment needed to start</p></div></div>
<div class="col-md-12 border_signup margin_signuptop"><a href="<?= $naatiApp ?>/signup" class="btn_gr btn_gre2" target="_blank" rel="noopener">Sign Up</a></div>
</div>
</div>

<div class="col-lg-4 col-md-4 col-sm-4">
<div class="package-item new-package-item est_pkg pack2" data-naati-plan="self-study">
<div class="package-header">
<div class="package-type">Self-Study</div>
<div class="package-price" data-naati-price>See price at sign-up</div>
</div>
<div class="borderWrap"><div class="borderStyle"></div></div>
<div class="package-items"><span class="img"><i class="fa fa-check-circle frs"></i></span><div class="col-right"><p>All practice dialogues in your language</p></div></div>
<div class="package-items"><span class="img"><i class="fa fa-check-circle frs"></i></span><div class="col-right"><p>Full mock tests (two dialogues, scored out of 90)</p></div></div>
<div class="package-items"><span class="img"><i class="fa fa-check-circle frs"></i></span><div class="col-right"><p>Feedback on every deduction with suggested versions</p></div></div>
<div class="package-items"><span class="img"><i class="fa fa-check-circle frs"></i></span><div class="col-right"><p>Recordings and transcripts of your attempts</p></div></div>
<div class="package-items borderNoneLast"><span class="img"><i class="fa fa-check-circle frs"></i></span><div class="col-right"><p>Introduction to CCL and Exam Preparation courses</p></div></div>
<div class="col-md-12 border_signup margin_signuptop"><a href="<?= $naatiApp ?>/enrol/self-study" class="btn_gr btn_gre2" data-naati-signup target="_blank" rel="noopener">Sign Up</a></div>
</div>
</div>

<div class="col-lg-4 col-md-4 col-sm-4">
<div class="package-item new-package-item est_pkg pack3" data-naati-plan="coaching">
<div class="package-header">
<div class="package-type">Coaching</div>
<div class="package-price" data-naati-price>Contact us</div>
</div>
<div class="borderWrap"><div class="borderStyle"></div></div>
<div class="package-items"><span class="img"><i class="fa fa-check-circle frs"></i></span><div class="col-right"><p><strong>Everything in Self-Study</strong></p></div></div>
<div class="package-items borderNoneLast"><span class="img"><i class="fa fa-check-circle frs"></i></span><div class="col-right"><p>Guidance from Benchmark Education teachers</p></div></div>
<div class="col-md-12 border_signup margin_signuptop"><a href="/contact-us" class="btn_gr btn_gre2" data-naati-signup>Contact Us</a></div>
</div>
</div>

</div>
</div>
</div>
</div>
<p class="byClicking DISTINCT_PTremove"><strong class="termsD">Start with a free account; you pay only when you choose a plan.</strong></p>
<p class="byClicking DISTINCT_PTremove">
By clicking the Sign-Up button, you agree with our <strong class="termsD"><a href="/terms-and-conditions" target="_blank">Terms and Conditions</a></strong> | <strong class="termsD"><a href="https://edubenchmark.com/disclaimer" target="_blank">Disclaimer</a></strong>
</p>
</div>

<!-- Testimonials: add NAATI students' reviews here once you have them, using the same markup as the OET page
     (#testimonials > .scrollable > .boxTest). Left out until real reviews exist. -->

<div class="container" id="faq">
<h2 class="text-left frquasked_heading colorBlack testTB mobileTestTB50">Frequently Asked Questions (FAQ)</h2>
<div class="pnel_g" style="padding-top:20px;">
<div class="accordion" id="acrCount">

<div class="accordion-head open">What is the NAATI CCL test?
<div class="arrow down"></div>
</div>
<div class="accordion-body" style="display:block;">
<p>The Credentialed Community Language (CCL) test checks your ability to interpret dialogues between an English speaker and a speaker of your community language. It is marked out of 90, and each of the two dialogues is marked out of 45.</p>
</div>

<div class="accordion-head">Which languages are available?
<div class="arrow down"></div>
</div>
<div class="accordion-body">
<p>English paired with Filipino (Tagalog) to start, with more community languages being added. <a href="/contact-us" class="discolor">Contact us</a> to ask about your language.</p>
</div>

<div class="accordion-head">How is my score estimated?
<div class="arrow down"></div>
</div>
<div class="accordion-body">
<p>Your recording is transcribed and each Meaning Unit of the segment is checked for omissions, insertions and distortions (1 point each). Language quality and fluency issues cost 0.5 points per occurrence. Pauses and start delays are measured from your audio.</p>
</div>

<div class="accordion-head">What do I need to take a mock test?
<div class="arrow down"></div>
</div>
<div class="accordion-body">
<p>A computer with a recent version of Chrome, Edge, Firefox or Safari, headphones or speakers, and a microphone. The player includes an equipment check before you start.</p>
</div>

<div class="accordion-head">Can I try it before I pay?
<div class="arrow down"></div>
</div>
<div class="accordion-body">
<p>Yes. Create a free account to open the introduction course and a free practice dialogue.</p>
</div>

<div class="accordion-head">Are the results official?
<div class="arrow down"></div>
</div>
<div class="accordion-body">
<p>No. Results are estimated scores to guide your preparation. Only NAATI issues official CCL results.</p>
</div>

<div class="haveQuestion">
<span class="havequestText">Have a question not on the list above?</span><br>
<span class="haveEmail">Email us at <a href="mailto:info@edubenchmark.com" style="color:#003471">info@edubenchmark.com</a> for a quick answer!</span>
</div>
<div class="readyTostart">
<div class="readyBox">
Ready to start studying? <a href="#pricetable" class="signUpProBTN">Sign up now</a>
</div>
<p class="disclaimernewAdd"><em>Benchmark Education Solutions is an online language training website and <strong style="color:#0c3a5e">IS NOT ASSOCIATED</strong> with <strong style="color:#0c3a5e">NAATI</strong> (National Accreditation Authority for Translators and Interpreters). Scores on this platform are estimates to guide your practice; they are not official NAATI results. Full disclaimer available <a href="https://edubenchmark.com/disclaimer">here</a>.</em></p>
</div>

</div>
</div>
</div>

<div class="stacti_btn_fixed2"><a href="#pricetable" class="myButton">PRICING</a></div>
</div>
<script src="/course/js/naaticourse.js?v=1.0.0"></script>

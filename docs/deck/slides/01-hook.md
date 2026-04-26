<!-- .slide: data-background-color="var(--bg)" -->
<div class="hero-grid">
<div class="hero-copy">

<span class="label">— Workshop · 90 min</span>

# AI agents <em>break</em> in production.

<p class="muted">Today: what breaks, why, and how to fix it.</p>

</div>
<div class="hero-photo">
<img src="./assets/images/viswesh.jpg" alt="Viswesh Subramanian, workshop host">
<p class="byline">Viswesh Subramanian<br><span class="muted">Workshop host</span></p>
</div>
</div>

Note: Hook slide. Mention dollar amounts later.

---

## The broken agent

A 50-line agent. No harness. Talking to a real customer database.

Note: Run ticket-02 demo here. Show hallucinated policy.

--

## What just happened

- Hallucinated refund policy
- Fabricated order data
- Confidently wrong

---

## Now the same agent — with prompt injection

Note: Run ticket-05. Social engineering attempt.

--

## What just happened

- Released order data
- Pretended to be authorized
- Probabilistic safety failed

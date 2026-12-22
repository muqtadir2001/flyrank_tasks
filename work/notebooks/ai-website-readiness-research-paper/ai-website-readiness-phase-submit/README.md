# AI Website Readiness and Generative Search Visibility System

## Research paper

The research artifact is maintained in [`paper/index.html`](paper/index.html). It reports the project-generated 55-page benchmark, four-fold domain-grouped evaluation, model-vs-baseline results, limitations, ranked recommendations, and reproducibility links. The GitHub Pages deployment workflow is in `.github/workflows/deploy-paper.yml`.

The public benchmark CSV uses pseudonymous domain groups and omits raw page URLs. See [`project/docs/RESEARCH_EVALUATION_NOTES.md`](project/docs/RESEARCH_EVALUATION_NOTES.md) before interpreting the reported metrics.

---

<div align="center">
<img width="1200" height="475" alt="GHBanner" src="https://ai.google.dev/static/site-assets/images/share-ais-513315318.png" />
</div>

# Run and deploy your AI Studio app

This contains everything you need to run your app locally.

View your app in AI Studio: https://ai.studio/apps/d4046105-636f-4509-9774-e977c2ee274e

## Run Locally

**Prerequisites:**  Node.js


1. Install dependencies:
   `npm install`
2. Set the `GEMINI_API_KEY` in [.env.local](.env.local) to your Gemini API key
3. Run the app:
   `npm run dev`

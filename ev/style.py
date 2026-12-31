"""One look for the three browser-side panels (simulator, map, trip planner)."""

BASE_CSS = """
.row { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin: 0 0 10px;
       padding: 10px 12px; border-radius: 12px; font-size: 0.92rem;
       background: var(--st-secondary-background-color); }
.row label { display: flex; align-items: center; gap: 6px; }
button, select { font: inherit; padding: 6px 14px; border-radius: 8px; cursor: pointer;
                 border: 1px solid #3a4854; color: inherit; background: var(--st-background-color); }
button { user-select: none; touch-action: none; }
button:hover, select:hover { border-color: var(--st-primary-color); }
button.primary { background: var(--st-primary-color); border-color: var(--st-primary-color);
                 color: #fff; font-weight: 600; min-width: 130px; }
input[type=checkbox], input[type=range] { accent-color: var(--st-primary-color); }
canvas { display: block; width: 100%; border-radius: 12px; border: 1px solid #2a3641; }
.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 10px;
         margin: 10px 0; }
.cards div { border: 1px solid #2a3641; border-radius: 12px; padding: 10px 14px;
             background: var(--st-secondary-background-color);
             font-size: 0.75rem; letter-spacing: 0.04em; text-transform: uppercase; color: #9fb0bd; }
.cards strong { display: block; margin-top: 2px; font-size: 1.55rem; letter-spacing: 0;
                text-transform: none; color: var(--st-text-color); }
p { color: #9fb0bd; font-size: 0.85rem; }
a { color: inherit; }
"""

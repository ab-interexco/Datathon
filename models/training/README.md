# How the team's Ministral model was trained

These two Colab notebooks are the team's own record of how `aegis-ministral:v2` (the language model
behind "Ask the language model") was built. They are kept here so the training can be read and
audited. AEGIS does not run them: the model is served by Ollama on the team's GPU server and called
as an API (decisions D-084, D-087). See docs/METHODS.md §11.1 and docs/LIMITATIONS.md §0.

| File | What it does |
|---|---|
| `AEGIS_Ministral_8B_FineTuning_T4.ipynb` | Fine-tunes `mistralai/Ministral-3-8B-Instruct-2512` with LoRA (r = 64, alpha 64, BF16 on an A100 GPU, 4 epochs, Unsloth + TRL; falls back to 4-bit QLoRA on smaller GPUs). Builds the 744 bilingual training examples (31 controls × 24 phrasings, 12 French + 12 English, with the French and English system prompts), splits them 85/15, trains, then tests 10 unseen hard cases and saves the LoRA adapter. |
| `AEGIS_Export_Ollama_GGUF.ipynb` | Merges the adapter into the base model, exports it to GGUF `Q4_K_M` (~4.9 GB) and writes the Ollama `Modelfile` (chat template, French system prompt, temperature 0). |

Notes
- Saved without outputs; they were run on Google Colab, not on this PC. Re-running needs a GPU and a Hugging Face download of the base model.
- The training data is generated inside the first notebook from a compressed table of the 31 controls (definitions, examples, French and English names); it is synthetic, not real incidents.
- The export notebook downloads the trained adapter from the team's Google Drive (file ID in the notebook). Keep that file private if the adapter must not be public.
- Added to the project on 16 December 2026 at the user's request; files copied unchanged.

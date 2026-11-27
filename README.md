# ProofCheck

A fact-checking assessment app. Upload a PDF, review suggested claims, and request live web checks with cited explanations and corrections.

## Current features

**Latest live evaluation (November 28, 2026):** all five public sample claims completed. The app verified NASA's founding year, corrected the Eiffel Tower year and byte size, rejected the France/Berlin assertion, and returned Insufficient evidence for the invented company. See `live-evaluation.csv` and `EVALUATION.txt`. The model labelled wrong dates/quantities False rather than Inaccurate; category consistency and stronger primary-source selection remain limitations.

- PDF upload with a 20 MB and 100-page limit.
- Text extraction with original page numbers.
- Page and word counts, page selection, and a text download.
- A fictional two-page sample PDF.
- Clear messages for empty, invalid, encrypted, and image-only documents.
- Session-scoped results; no upload files are saved by the app.
- English-language claim suggestions for dates, numbers, percentages, financial and technical figures, and selected factual relationships.
- Category filters, source context, original page numbers, and a CSV download of suggestions.
- Live web verification through Gemini + Tavily (free tiers, default), or the OpenAI Responses API (paid), with clickable evidence sources and supported corrections.
- Session-only API-key entry, or server-side secrets for deployment.
- Select up to five claims per run; existing results are reused unless a fresh check is requested.
- CSV verification reports including unchecked claims and error states.
- A public-topic test PDF with intentional errors, separate from the fictional reader sample.

**Gemini + Tavily completed a successful live check on November 27, 2026:** the public sample claim "NASA was established in 1958" returned Verified with links to NASA and the Eisenhower Presidential Library, among other sources. This confirms the connection and one complete workflow; it does not establish general fact-checking accuracy. Broader real-world evaluation and successful OpenAI verification remain outstanding. All 40 automated tests passed with simulated provider responses. Deployment and the assessment demo video are still outstanding. PDF reading and claim suggestions work without keys. Live checks require the selected provider's keys and available quota. Uploaded content is treated as document data, never executable code or instructions.

## Run locally

Use Python 3.11 or 3.12. In a terminal inside this folder:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Open the local URL printed by Streamlit. Click **Try a sample PDF**, then choose page 2 to try the page selector. Upload a different PDF to replace the sample.

Below the text preview, click **Find claims**. The fictional sample produces five suggestions. Filter by type, expand source context, or download all suggestions as CSV. Removing or replacing the uploaded document clears its prior results.

## Enable live verification

### Free tiers (default)

1. Create a Gemini key at https://aistudio.google.com/api-keys using a project on the free tier.
2. Create a Tavily key at https://app.tavily.com/ using the free Researcher plan. Leave pay-as-you-go off.
3. Select **Gemini + Tavily (free tiers)** in the sidebar. Enter each key in its matching password field and press Enter. The OpenAI key cannot be used in these fields.
4. Click **Try fact-check test PDF**, **Find claims**, then **Verify selected claims** with one selected statement.

Gemini 3.1 Flash-Lite offers free input/output within account limits. Tavily offers 1,000 free monthly credits; this app uses one or two basic searches per claim (one credit each), plus up to two Gemini requests. Allowances, model availability, and region eligibility can change. Keep the accounts on their free plans: the app cannot inspect account billing settings or guarantee no charges on paid accounts. It does not enable billing, retry automatically, or fall back to OpenAI.

Selected statements and up to 5,000 characters of context go to Gemini. Generated queries go to Tavily; retrieved page text goes back to Gemini. Google's free tier may use submitted content to improve its products. Use public test documents rather than private documents. **Clear free-tier keys** removes entered session keys; configured server secrets remain until removed from server settings.

For deployment use `GEMINI_API_KEY`, `TAVILY_API_KEY`, and optionally `GEMINI_MODEL` (default `gemini-3.1-flash-lite`). Example secrets contain placeholders only.

Free-tier checks first generate up to two neutral queries, retrieve up to five Tavily results per query, and judge only the retrieved source text. Source URLs and evidence validation use the same checks as the OpenAI backend. Empty research produces Insufficient evidence. Provider failures remain Not checked. Search snippets and truncated pages can omit context; manually inspect sources. Changing the provider/model clears prior results so they cannot silently substitute for a check with the new backend.

Pricing and API references (checked November 27, 2026):
- https://ai.google.dev/gemini-api/docs/pricing#gemini-3.1-flash-lite
- https://help.tavily.com/articles/8298987937-billing-credits-usage-limits
- https://docs.tavily.com/documentation/api-reference/endpoint/search
- https://ai.google.dev/api/generate-content

### OpenAI (optional paid backend)

Select **OpenAI (paid API)** in the sidebar, then:

1. Create a key at https://platform.openai.com/api-keys. Ensure the account has available API credits or billing configured.
2. Enter it in the **OpenAI API key** password field in the app sidebar. Keep keys out of chat, screenshots, GitHub, and shared files. Revoke and replace any exposed key.
3. Click **Try fact-check test PDF**, then **Find claims**. Start with one statement selected.
4. Click **Verify selected claims**. A live check sends that claim and up to 5,000 characters of surrounding context to OpenAI. Search queries may also go to search providers. It does not send the full PDF file.
5. Review the verdict, explanation, source links, and correction. Download the verification report if useful.

The sidebar key is kept in session memory. **Clear session key** clears that entered key. A server-configured key is separate and remains active until removed from server configuration. The app never writes an entered key to disk or logs it. Requests set `store=false`; provider processing and retention are still governed by its policies.

For deployment, set `OPENAI_API_KEY` in Streamlit's secrets settings. `.streamlit/secrets.toml.example` shows the format and contains no real credentials. `OPENAI_MODEL` defaults to `gpt-6.1-terra`; an override must support Responses API web search, structured output, and low reasoning effort.

## How an OpenAI check works

1. A request requires the hosted `web_search` tool, enables live access, and collects cited evidence and source metadata. It is limited to three tool calls.
2. A second request assesses the research with a strict JSON schema. It references only IDs in the source registry from the first response.
3. The app validates source IDs, verdict shape, and required evidence/corrections. It rejects missing searches, incomplete responses, refusals, and invented source IDs. It downgrades mismatched entities, periods, or units to **Insufficient evidence**.

There are at most two API requests per selected claim, each capped at 5,000 output tokens. Provider tool and token charges apply. Network requests are not automatically retried. A batch stops on the first service error; existing successful results remain available. Rechecking can incur additional charges. The app is not a hard account-wide spending limiter.

### Verdict meanings

- **Verified:** sources support the statement for its stated period and scope.
- **Inaccurate:** a specific detail or framing is wrong, with a supported correction.
- **False:** evidence directly contradicts the main assertion, with a supported correction.
- **Insufficient evidence:** no reliable conclusion can be drawn from the research.
- **Not checked:** no check was requested, or a request failed.

The assignment places "no evidence found" under False. This implementation deliberately reports that case as **Insufficient evidence** rather than claiming absence of evidence proves falsehood. Explain this reporting decision in the submission. API failures are never labelled False.

Dates inside a historical statement are preserved: an accurate past figure is not automatically wrong just because newer data exists. Source summaries and judgement are model-generated, not independently guaranteed. Click the sources to inspect their support.

## Publish to Streamlit Community Cloud

1. Create a GitHub repository containing this folder's files, including `.streamlit/config.toml`, `sample.pdf`, and `web-test.pdf`.
2. Sign in to Streamlit Community Cloud and connect that repository.
3. Set the main file to `app.py` and choose Python 3.11 or 3.12.
4. Configure `GEMINI_API_KEY` and `TAVILY_API_KEY` in the app's secrets settings so reviewers do not need their own keys. Alternatively configure `OPENAI_API_KEY` and select the paid backend.
5. Deploy and open the generated URL. Test a PDF upload and a live verification in the deployed app.

Do not commit API keys. Before wider public access, add authentication or enforce per-user/account quotas; the current per-run selection limit does not prevent repeated paid requests.

Official instructions: https://docs.streamlit.io/deploy/streamlit-community-cloud/get-started

## Next milestones

See `EVALUATION.txt` for observed live results, the date-comparability fix, and pending acceptance checks. `DEMO-SCRIPT.txt` is the recording plan, not a completed video. A GitHub Actions workflow is prepared; it has not run on GitHub until the repository is published.

1. Improve claim recall and splitting with an AI model; the current offline rules provide a starting point.
2. Complete real API evaluation on true, false, outdated, ambiguous, and unsupported claims. Inspect source support manually.
3. Publish the completed app, prepare the GitHub repository, and record a 30-second demo.

The fictional reader sample intentionally has no real-world evidence. Use **Try fact-check test PDF** for initial live checks. Expected checks include NASA's founding year, the Eiffel Tower opening year, the capital of France, and the number of bits in a byte. The invented Zorblax claim should not be marked false merely because search finds no evidence.

## Limitations

No OCR is included. Image-only PDFs need OCR before use. Text ordering and tables may not match the original PDF layout. Claim suggestions use conservative English rules, not semantic understanding: they can miss claims, include irrelevant statements, or combine multiple assertions in a sentence. Sentences longer than 1,800 characters are excluded; claims spanning PDF pages are not joined. A missing suggestion is never evidence of accuracy. Dates are preserved rather than judged outdated automatically. Extraction is bounded by file size, page count, text length, and decoded page-content size, but complex or malicious PDFs need stronger process isolation and execution limits before broader production use. This prototype is intended for ordinary assessment documents.

## Run the tests

```powershell
python -m unittest discover -s tests -v
```

The test suite covers PDF extraction, claim detection, UI controls, provider routing, both-key requirements, bounded free-tier search requests, evidence validation, source URL filtering, missing credentials, provider failures, timeouts, report export, and session reuse. Tests mock API responses and do not contact services. Clicking live verification in the app DOES contact the selected providers and uses their account allowances.

## Implementation references

- https://developers.openai.com/api/docs/quickstart
- https://developers.openai.com/api/docs/guides/tools-web-search
- https://developers.openai.com/api/docs/guides/structured-outputs
- https://developers.openai.com/api/docs/models/gpt-6.1-terra

"""Streamlit controls for credentials, selected live checks, and evidence reports."""
import os
import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError
from verification import DEFAULT_MODEL, VerificationError, error_result, report_csv, verify_claim
from free_verification import FREE_MODEL, verify_free_claim


def _setting(name: str, default: str = "") -> str:
    value = os.environ.get(name)
    if value:
        return value
    try:
        return str(st.secrets.get(name, default))
    except (FileNotFoundError, StreamlitSecretNotFoundError):
        return default


def _clear_key():
    st.session_state["session_api_key"] = ""


def _clear_free_keys():
    st.session_state["session_gemini_key"] = ""
    st.session_state["session_tavily_key"] = ""


def connection_settings() -> tuple[str, str, str, str]:
    server_key = _setting("OPENAI_API_KEY")
    model = _setting("OPENAI_MODEL", DEFAULT_MODEL)
    with st.sidebar:
        st.divider()
        st.subheader("Live web checks")
        provider = st.radio("Verification service", ["Gemini + Tavily (free tiers)", "OpenAI (paid API)"], key="verification_provider")
        if provider.startswith("Gemini"):
            st.caption("1. Create the two free keys below. 2. Paste them here and press Enter. 3. Try the fact-check test PDF.")
            gemini = st.text_input("Gemini API key", type="password", key="session_gemini_key")
            st.link_button("Get free Gemini key", "https://aistudio.google.com/api-keys")
            tavily = st.text_input("Tavily API key", type="password", key="session_tavily_key")
            st.link_button("Get free Tavily key", "https://app.tavily.com/")
            if gemini or tavily:
                st.button("Clear free-tier keys", on_click=_clear_free_keys, key="clear_free_keys")
            gemini = gemini.strip() or _setting("GEMINI_API_KEY").strip()
            tavily = tavily.strip() or _setting("TAVILY_API_KEY").strip()
            st.caption("Both keys entered; ready to try a check. Keys are not validated yet." if gemini and tavily else "Both keys are needed for live checks.")
            st.caption("Keep Gemini on the free tier and Tavily on the free Researcher plan with pay-as-you-go off. Free quotas and region eligibility apply. This app cannot inspect your billing settings.")
            st.caption("Use public sample documents: Gemini's free tier may use submitted content to improve Google's products. Keys stay in session memory and are not saved by this app.")
            return gemini, _setting("GEMINI_MODEL", FREE_MODEL), "free", tavily
        entered_key = st.text_input("OpenAI API key", type="password", key="session_api_key", help="For this session only. Never paste keys into chat or commit them to GitHub.")
        if entered_key:
            st.caption("Session key entered. It has not been validated yet.")
            st.button("Clear session key", on_click=_clear_key, key="clear_api_key")
        elif server_key:
            st.caption("A key is configured on the server.")
        else:
            st.caption("Add a key to enable live checks. PDF reading and claim suggestions work without one.")
        st.link_button("Get an API key", "https://platform.openai.com/api-keys")
        st.caption("Live checks use API credits. The key stays in session memory; this app does not write it to a file.")
    return (entered_key.strip() or server_key.strip()), model, "openai", ""


def verification_controls(claims, fingerprint: str, stem: str, api_key: str, model: str, provider="openai", search_key=""):
    # Results from a different backend/model must not silently satisfy a new check.
    backend = (provider, model)
    if st.session_state.get("verification_backend") != backend:
        st.session_state["verification_results"] = {}
        st.session_state["verification_backend"] = backend
    results = st.session_state.setdefault("verification_results", {})
    ready = bool(api_key and (provider != "free" or search_key))
    st.markdown("#### Check against the live web")
    st.write("Choose up to five statements. Start with one to check your connection.")
    by_id = {claim.id: claim for claim in claims}
    selected_ids = st.multiselect("Statements to verify", options=list(by_id), default=[claims[0].id],
        format_func=lambda claim_id: f"{claim_id} · Page {by_id[claim_id].page} · {by_id[claim_id].text[:110]}",
        max_selections=5, key=f"verify_selection_{fingerprint[:12]}")
    if provider == "free":
        st.caption("Verify sends selected statements and nearby text to Gemini, and generated search queries to Tavily. Each claim uses up to two searches and two Gemini requests. Free allowances are limited; accounts with billing enabled may be charged.")
    else:
        st.caption("Clicking Verify sends the selected statements and nearby text to OpenAI. Web search may send search queries to search providers. API usage is charged to the connected account.")
    if not ready:
        st.info("Add both Gemini and Tavily keys in the sidebar to turn on live verification." if provider == "free" else "Add your API key in the sidebar to turn on live verification.")
    force = st.checkbox("Check again even if a result is already available", key=f"recheck_{fingerprint[:12]}")
    if st.button("Verify selected claims", type="primary", disabled=not ready or not selected_ids, key="verify_claims"):
        pending = [by_id[cid] for cid in selected_ids if force or cid not in results or results[cid].error]
        if not pending:
            st.info("These statements already have results from this session. Select Check again to run a fresh search.")
        else:
            progress = st.progress(0, text="Starting live verification…")
            for index, claim in enumerate(pending):
                progress.progress(index / len(pending), text=f"Checking {claim.id} ({index+1} of {len(pending)}): searching for sources and comparing evidence…")
                try:
                    results[claim.id] = (verify_free_claim(claim, api_key, search_key, model) if provider == "free"
                                         else verify_claim(claim, api_key, model))
                except VerificationError as exc:
                    results[claim.id] = error_result(claim, str(exc), model)
                    # Stop the batch on service errors rather than repeatedly spending credits.
                    st.error(f"{claim.id}: {exc}")
                    progress.empty()
                    break
                except Exception:
                    results[claim.id] = error_result(claim, "An unexpected response prevented verification. No verdict was accepted. Try again later.", model)
                    st.error(f"{claim.id}: The response could not be processed. The remaining statements were not checked.")
                    progress.empty()
                    break
            else:
                progress.progress(1.0, text="Selected checks completed. Review the evidence below.")
    if results:
        checked = sum(not result.error for result in results.values())
        st.caption(f"{checked} statement(s) checked this session. Results remain unchanged until you request a fresh check.")
        st.download_button("Download verification report (CSV)", report_csv(claims, results), file_name=f"{stem}_verification.csv", mime="text/csv", key="verification_download")
    return results


def show_verification(result):
    if result.error:
        st.warning("Not checked — " + result.explanation)
        return
    if result.status == "Verified":
        st.success("Verified")
    elif result.status in ("Inaccurate", "False"):
        st.error(result.status)
    else:
        st.warning("Insufficient evidence")
    st.text(result.explanation)
    if result.correction:
        st.markdown("**Supported correction**")
        st.text(result.correction)
    for item in result.evidence:
        st.link_button(f"{item.source.id}: {item.source.title}", item.source.url)
        st.caption(item.source.url)
        st.text(item.summary)
    st.caption(f"Checked at {result.checked_at} · Model: {result.model}. Evidence summaries are AI-generated; review the linked sources.")
    if result.search_queries:
        with st.expander(f"Search queries for {result.claim_id}"):
            for query in result.search_queries:
                st.text(query)

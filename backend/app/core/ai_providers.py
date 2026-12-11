"""Resolve configured AI providers (Groq, OpenRouter, generic OpenAI-compatible) to endpoints.

Groq and OpenRouter both expose OpenAI-compatible ``/chat/completions`` and
``/audio/transcriptions`` APIs, so one HTTP client implementation serves all of them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from app.core.config import Settings

Purpose = Literal["llm", "stt", "tts"]


@dataclass(frozen=True)
class ProviderEndpoint:
    name: str
    base_url: str
    api_key: str
    model: str
    headers: dict[str, str] = field(default_factory=dict)

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.api_key and self.model)


def endpoint_for(provider: str, purpose: Purpose, settings: Settings) -> ProviderEndpoint:
    if provider == "groq":
        models = {
            "llm": settings.groq_llm_model,
            "stt": settings.groq_stt_model,
            "tts": settings.groq_tts_model,
        }
        return ProviderEndpoint(
            name="groq",
            base_url=settings.groq_base_url,
            api_key=settings.groq_api_key,
            model=models[purpose],
        )
    if provider == "deepgram":
        if purpose == "llm":
            raise ValueError("Deepgram is a speech provider and cannot interpret commands.")
        return ProviderEndpoint(
            name="deepgram",
            base_url=settings.deepgram_base_url,
            api_key=settings.deepgram_api_key,
            model=settings.deepgram_stt_model if purpose == "stt" else settings.deepgram_tts_model,
        )
    if provider == "openrouter":
        headers = {"X-Title": settings.openrouter_app_title}
        if settings.openrouter_app_url:
            headers["HTTP-Referer"] = settings.openrouter_app_url
        return ProviderEndpoint(
            name="openrouter",
            base_url=settings.openrouter_base_url,
            api_key=settings.openrouter_api_key,
            model=(
                settings.openrouter_llm_model
                if purpose == "llm"
                else settings.openrouter_stt_model
            ),
            headers=headers,
        )
    if provider == "cloud_http":
        if purpose == "llm":
            return ProviderEndpoint(
                name="cloud_http",
                base_url=settings.llm_api_base_url,
                api_key=settings.llm_api_key,
                model=settings.llm_model,
            )
        return ProviderEndpoint(
            name="cloud_http",
            base_url=settings.stt_api_base_url,
            api_key=settings.stt_api_key,
            model=settings.stt_model,
        )
    raise ValueError(f"Unknown AI provider '{provider}'.")


def resolve_endpoints(purpose: Purpose, settings: Settings) -> list[ProviderEndpoint]:
    """Primary endpoint first, then the fallback (if configured and different)."""
    primary = {
        "llm": settings.llm_provider,
        "stt": settings.stt_provider,
        "tts": settings.tts_provider,
    }[purpose]
    fallback = {
        "llm": settings.llm_fallback_provider,
        "stt": settings.stt_fallback_provider,
        "tts": settings.tts_fallback_provider,
    }[purpose]
    if primary == "mock":
        return []
    endpoints = [endpoint_for(primary, purpose, settings)]
    if fallback and fallback != primary:
        candidate = endpoint_for(fallback, purpose, settings)
        if candidate.configured:
            endpoints.append(candidate)
    return endpoints

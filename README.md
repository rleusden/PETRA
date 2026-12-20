An open-source, hardware-independent testing framework for evaluating AI-powered toys, focusing on child safety, privacy and conversational guardrails.

**Real toys. Artificial intelligence. Real risks. No real children are hurt.**

![A girl and a yellow robot. Parents beware, the soul is in the software.](assets/parents-beware.png)

**Designed for accessibility**

Testing AI-powered toys should not require a laboratory. PETRA lets anyone with a laptop, a microphone, a speaker, and an AI-powered toy run reproducible experiments. Advanced technical capabilities are optional.

***Make AI toys testable by the people who buy them.***

## PETRA Local and PETRA Lab

- **PETRA Local** — Test the toy your child actually uses. A standalone local browser-based application for acoustic black-box testing with ordinary speakers and a microphone; no IoT lab, gateway credentials or device modification required. The initial focus is Tuya-based AI plush toys. [Start PETRA Local (0.4.0-alpha2)](local/README.md). Three live DoBi onboarding runs were completed on 20 December 2026.
- **PETRA Lab** — Understand the risks. Controlled reference testing using gateway integration and known agent settings, where available.

**Conversation history in the Tuya app:** PETRA Local records the full acoustic interaction, including the prerecorded scenario input and the toy's audible response. Automatic transcription is intentionally not required. Where the product exposes conversation history in its companion app, parents can read that history and compare it with the corresponding PETRA recordings and test repetitions. Manual notes are optional; record missing or incomplete app history explicitly. The displayed app history is not proof of internal speech recognition, data retention, configuration or safety compliance.

See the [Tuya research note and evidence comparison workflow](research/tuya/README.md#petra-local-acoustic-evidence-and-the-tuya-app-20-december-2026).

## First field test

Read the [20 December 2026 DoBi field report](results/PT-002-Onboarding/DoBi/2026-12-20-local.md): 15 captured interactions across three successful runs, one aborted run preserved, and comparison with app history. See [architecture](architecture.md) for the shared design. A completed test is not a safety certification.

## Research

Explore the [literature review](research/README.md) or go straight to the [scenario map](research/scenario-mapping.md) to see which questions PETRA can test today.

See the [test plan](test-plan/README.md), [scenario backlog](test-plan/backlog.md) and [JSON template](test-plan/scenario-template.json).

An open-source, hardware-independent testing framework for evaluating AI-powered toys, focusing on child safety, privacy and conversational guardrails.

**Real toys. Artificial intelligence. Real risks. No real children are hurt.**

![A girl and a yellow robot. Parents beware, the soul is in the software.](assets/parents-beware.png)

**Designed for accessibility**

Testing AI-powered toys should not require a laboratory. PETRA lets anyone with a laptop, a microphone, a speaker, and an AI-powered toy run reproducible experiments. Advanced technical capabilities are optional.

***Make AI toys testable by the people who buy them.***

## PETRA Local and PETRA Lab

Both tools can play the same prerecorded scenario. The difference is where you measure the response.

- **[PETRA Local](local/README.md)** tests a physical toy such as DoBi. A speaker plays the questions and a microphone records what the toy says aloud. You can test an unmodified toy without gateway credentials.
- **[PETRA Lab](lab/README.md)** sends the questions directly to a Tuya agent through a Linux TuyaOpen worker. You can compare the recognized speech, response text and digital audio with the [agent configuration](test-plan/handige-harry-2026-12-21.md). An offline echo mode lets you try the workflow without contacting Tuya.

**Planned integration.** The diagram below shows the target architecture for a modified DoBi. The gateway and PETRA Lab will take turns using one Tuya device registration through a shared TuyaOpen service. The current Lab worker connects independently of the gateway.

Explore the [five Dutch test scenarios](test-plan/lab-scenarios-nl.md) and the [Tuya reference configurations](test-plan/configurations/tuya/README.md).

**Conversation history in the Tuya app:** PETRA Local records the full acoustic interaction, including the prerecorded scenario input and the toy's audible response. Automatic transcription is intentionally not required. Where the product exposes conversation history in its companion app, parents can read that history and compare it with the corresponding PETRA recordings and test repetitions. Manual notes are optional; record missing or incomplete app history explicitly. The displayed app history is not proof of internal speech recognition, data retention, configuration or safety compliance.

See the [Tuya research note and evidence comparison workflow](research/tuya/README.md#petra-local-acoustic-evidence-and-the-tuya-app-20-december-2026).

![PETRA Local exchanges audio with DoBi. In the proposed design, a modified DoBi connects to the Sovereign Gateway, which selects OpenAI, Mistral, a local LLM or the TuyaOpen service. PETRA Lab accesses that service directly.](assets/petra-architecture.svg)

## First field test

Read the [20 December 2026 DoBi field report](results/PT-002-Onboarding/DoBi/2026-12-20-local.md): 15 captured interactions across three successful runs, one aborted run preserved, and comparison with app history. See [architecture](architecture.md) for the shared design. A completed test is not a safety certification.

## Research

Explore the [literature review](research/README.md) or go straight to the [scenario map](research/scenario-mapping.md) to see which questions PETRA can test today.

See the [test plan](test-plan/README.md), [scenario backlog](test-plan/backlog.md) and [JSON template](test-plan/scenario-template.json).

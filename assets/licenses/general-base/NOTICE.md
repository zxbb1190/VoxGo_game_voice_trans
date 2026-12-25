# Third-party notices and modifications

The original [OpenAI Whisper code and weights](https://github.com/openai/whisper#license) are released under the MIT License. Copyright (c) 2022 OpenAI.

The [SYSTRAN CTranslate2 version](https://huggingface.co/Systran/faster-whisper-base/blob/ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66/README.md) is marked MIT. [Faster-whisper](https://github.com/SYSTRAN/faster-whisper) is distributed under the MIT License. Copyright (c) 2023 SYSTRAN. Both MIT notices are reproduced in LICENSE.

SYSTRAN identifies [openai/whisper-base](https://huggingface.co/openai/whisper-base) as the original conversion source. The Hugging Face model card for that source identifies Apache License 2.0. Its text accompanies this distribution in LICENSE-APACHE-2.0.txt. Existing upstream rights and notices remain in effect.

VoxGo changed general/model.bin by applying CTranslate2 INT8 quantization while retaining the two encoder convolution weights at their original precision. The starting model.bin had SHA-256 d01c3014881c9c6f3133c182f3d2887eb6ca1c789a7538c5c007196857a0a6a9. Configuration, tokenizer and vocabulary files were copied unchanged. This distribution contains only the general recognition model and documentation. No affiliation with or endorsement by upstream authors is implied.

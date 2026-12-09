"""App-owned UI catalog: English key -> Chinese, Japanese, Korean, Russian.

Runtime values and external content are not translated. No network required.
"""

MESSAGES = {
    "Hold for subtitle history": ["按住回看字幕", "長押しで字幕履歴を表示", "길게 눌러 자막 기록 보기", "Удерживайте для просмотра субтитров"],
    "Recent subtitles": ["最近字幕", "最近の字幕", "최근 자막", "Недавние субтитры"],
    "Release to go live": ["松开返回实时字幕", "離すとライブ字幕に戻ります", "놓으면 실시간 자막으로 돌아갑니다", "Отпустите для возврата к текущим субтитрам"],
    "No subtitles yet": ["还没有可回看的字幕", "まだ字幕がありません", "아직 자막이 없습니다", "Субтитров пока нет"],
    "Translation issue": ["翻译异常", "翻訳エラー", "번역 오류", "Ошибка перевода"],
    "Details": ["查看详情", "詳細", "자세히", "Подробнее"],
    "Check the API key and model access.": ["检查 API Key 和模型访问权限。", "API キーとモデルの利用権限を確認してください。", "API 키와 모델 접근 권한을 확인하세요.", "Проверьте ключ API и доступ к модели."],
    "Verify or repair the offline model.": ["请校验或修复离线模型。", "オフラインモデルを検証または修復してください。", "오프라인 모델을 확인하거나 복구하세요.", "Проверьте или восстановите офлайн-модель."],
    "Check your quota and retry later.": ["请检查可用额度，稍后重试。", "利用制限を確認し、後で再試行してください。", "할당량을 확인하고 나중에 다시 시도하세요.", "Проверьте лимит и повторите попытку позже."],
    "Check the proxy, port and network connection.": ["请检查代理、端口和网络连接。", "プロキシ、ポート、ネットワーク接続を確認してください。", "프록시, 포트 및 네트워크 연결을 확인하세요.", "Проверьте прокси, порт и подключение к сети."],
    "Check the output limit or try a faster model.": ["请检查输出上限或尝试更快的模型。", "出力上限を確認するか、より高速なモデルをお試しください。", "출력 한도를 확인하거나 더 빠른 모델을 사용해 보세요.", "Проверьте лимит вывода или попробуйте более быструю модель."],
    "Check the translation settings and run a test.": ["请检查翻译设置并测试。", "翻訳設定を確認し、テストしてください。", "번역 설정을 확인하고 테스트하세요.", "Проверьте настройки перевода и запустите тест."],
    "Settings changed. Test again.": ["设置已更改，请重新测试。", "設定が変わりました。再テストしてください。", "설정이 변경되었습니다. 다시 테스트하세요.", "Настройки изменились. Повторите тест."],
    "Offline": ["离线", "オフライン", "오프라인", "Офлайн"],
    "Voice end to visible subtitle": ["说完到字幕显示", "発話終了から字幕表示まで", "발화 종료부터 자막 표시까지", "От конца речи до появления субтитров"],
    "Latest": ["最近一次", "直近", "최근", "Последнее"],
    "Waiting for the first visible translation.": ["等待首条译文显示。", "最初の訳文の表示を待っています。", "첫 번역 자막을 기다리는 중입니다.", "Ожидание первого перевода на экране."],
    "Queue": ["排队", "待機", "대기", "Очередь"],
    "Latest processing stages": ["最近一次处理耗时", "直近の処理時間", "최근 처리 시간", "Этапы последней обработки"],
    "Try a lighter recognition model.": ["可尝试更小的语音识别模型。", "小さい音声認識モデルをお試しください。", "더 작은 음성 인식 모델을 사용해 보세요.", "Попробуйте меньшую модель распознавания."],
    "Check the translation service and connection.": ["请检查翻译服务和网络连接。", "翻訳サービスと通信状況を確認してください。", "번역 서비스와 연결을 확인하세요.", "Проверьте сервис перевода и сеть."],
    "Multiple instances. Select one in Settings.": ["多个实例，请在设置中选择", "複数の候補があります。設定で選択してください。", "여러 인스턴스가 있습니다. 설정에서 선택하세요.", "Несколько экземпляров. Выберите один в настройках."],
    "Waiting for the selected application to restart.": ["等待应用重新启动", "アプリの再起動を待機中", "앱이 다시 시작되기를 기다리는 중", "Ожидание перезапуска приложения"],
    "Reconnecting to app audio": ["正在重连应用音频", "アプリ音声に再接続中", "앱 오디오에 다시 연결 중", "Повторное подключение к звуку приложения"],
    "Includes child processes. Reconnects after restart. Select manually if multiple instances match.": ["包含子进程。应用重启后自动重连，同一路径有多个实例时请手动选择。", "子プロセスを含み、再起動時に再接続します。候補が複数ある場合は手動で選択します。", "하위 프로세스도 포함합니다. 다시 시작하면 재연결합니다. 여러 개면 직접 선택하세요.", "Включает дочерние процессы. Подключается после перезапуска. Если экземпляров несколько, выберите вручную."],
    "Tests one sentence. Check live audio and subtitles in Help & Feedback.": ["仅测试一句文本。实际收音与出字幕请在帮助与反馈中检测。", "テストは 1 文です。音声と字幕は「ヘルプとフィードバック」で確認してください。", "한 문장을 테스트합니다. 실제 소리와 자막은 도움말 및 피드백에서 확인하세요.", "Тест одного предложения. Проверьте звук и субтитры в разделе помощи и обратной связи."],
    "Model downloaded. Use Verify / Repair Model to test both translation directions.": [
        "模型已下载。点击“校验 / 修复模型”可测试中英双向翻译。",
        "ダウンロード済みです。「モデルの検証 / 修復」で双方向の翻訳をテストできます。",
        "모델을 다운로드했습니다. 모델 확인 / 복구로 양방향 번역을 테스트하세요.",
        "Модель скачана. Нажмите «Проверить / восстановить модель», чтобы проверить перевод в обе стороны."
    ],
    "Model files verified, but offline translation failed.": [
        "模型文件完整，但离线翻译测试失败。", "ファイルは正常ですが、オフライン翻訳に失敗しました。",
        "모델 파일은 정상이지만 오프라인 번역 테스트에 실패했습니다.", "Файлы проверены, но тест офлайн-перевода не пройден."
    ],
    "Testing both translation directions…": [
        "正在测试中英双向翻译…", "双方向の翻訳をテスト中…", "양방향 번역 테스트 중…", "Проверка перевода в обе стороны…"
    ],
    "Network proxy": ["网络代理", "ネットワークプロキシ", "네트워크 프록시", "Сетевой прокси"],
    "Use system proxy": ["跟随系统", "システム設定を使用", "시스템 설정 사용", "Системные настройки"],
    "Manual HTTP proxy": ["手动指定 HTTP 代理", "HTTP プロキシを手動指定", "HTTP 프록시 직접 지정", "Задать HTTP-прокси"],
    "Direct connection": ["直连", "直接接続", "직접 연결", "Прямое подключение"],
    "Connection mode": ["连接方式", "接続方法", "연결 방식", "Режим подключения"],
    "Proxy host": ["代理地址", "プロキシホスト", "프록시 주소", "Адрес прокси"],
    "Proxy port": ["代理端口", "プロキシポート", "프록시 포트", "Порт прокси"],
    "[Translation failed] Cannot reach the proxy. Check its address, port and service.": ["[翻译失败] 无法连接代理，请检查代理地址、端口和代理程序。", "[翻訳失敗] プロキシのアドレス、ポート、起動状態を確認してください。", "[번역 실패] 프록시 주소, 포트와 실행 상태를 확인하세요.", "[Ошибка перевода] Проверьте адрес, порт и доступность прокси."],

    "GPU recognition is unavailable. No CUDA-capable NVIDIA GPU was detected. Your previous device is still selected.": [
        "GPU 识别不可用：未检测到支持 CUDA 的 NVIDIA 显卡。已保留原识别设备。",
        "GPU 認識を使用できません。CUDA 対応の NVIDIA GPU が検出されなかったため、元の認識デバイスを使用します。",
        "GPU 인식을 사용할 수 없습니다. CUDA를 지원하는 NVIDIA GPU를 찾지 못해 기존 인식 장치를 유지합니다.",
        "Распознавание на GPU недоступно. Видеокарта NVIDIA с поддержкой CUDA не обнаружена. Сохранено прежнее устройство."
    ],
    "GPU recognition defaults to Balanced. Fast mode and thread count are available when you select CPU.": [
        "GPU 识别默认使用均衡模式。极速模式和线程数仅适用于 CPU；切换到 CPU 后可调整。",
        "GPU 認識の既定はバランスモードです。高速モードとスレッド数の設定は CPU 選択時に利用できます。",
        "GPU 인식의 기본값은 균형 모드입니다. 고속 모드와 스레드 수는 CPU를 선택하면 조정할 수 있습니다.",
        "Для GPU по умолчанию выбран сбалансированный режим. Быстрый режим и настройка числа потоков доступны при выборе CPU."
    ],
    "Auto detection uses CPU. Fast mode and CPU threads are available.": [
        "自动检测使用 CPU，可调整极速模式和线程数。",
        "自動検出で CPU を使用します。高速モードとスレッド数を選択できます。",
        "자동 감지 결과 CPU를 사용합니다. 고속 모드와 CPU 스레드 수를 설정할 수 있습니다.",
        "Автоматически выбран CPU. Доступны быстрый режим и настройка числа потоков."
    ],
    "Use offline translation (no API key)\nChinese ↔ English only": [
        "使用离线翻译（无需 API Key）\n仅支持中文与英语互译",
        "オフライン翻訳を使う（API キー不要）\n中国語と英語の相互翻訳のみ",
        "오프라인 번역 사용(API 키 불필요)\n중국어 ↔ 영어만 지원",
        "Использовать офлайн-перевод без ключа API\nТолько китайский ↔ английский",
    ],
    "Use my translation API\nChinese, English, Japanese, Korean and Russian": [
        "使用我的翻译 API\n支持中文、英语、日语、韩语和俄语",
        "自分の翻訳 API を使う\n中国語・英語・日本語・韓国語・ロシア語",
        "내 번역 API 사용\n중국어, 영어, 일본어, 한국어, 러시아어 지원",
        "Использовать свой API перевода\nКитайский, английский, японский, корейский и русский",
    ],
    "Play sample speech": ["播放示例语音", "サンプル音声を再生", "예시 음성 재생", "Воспроизвести образец речи"],
    "The sample plays through your default speakers. To check game audio, play speech in the game.": ["示例从默认扬声器播放。验证游戏收音时，请让游戏本身发声。", "サンプルは既定のスピーカーで再生します。ゲーム音声の確認にはゲーム内の会話を再生してください。", "기본 스피커로 예시를 재생합니다. 게임 소리를 확인하려면 게임 안에서 대사를 재생하세요.", "Образец воспроизводится через динамики по умолчанию. Для проверки захвата игры включите речь в самой игре."],
    "Sample playback failed. Check the default playback device.": ["示例播放失败，请检查默认播放设备。", "再生できませんでした。既定の再生デバイスを確認してください。", "재생하지 못했습니다. 기본 재생 장치를 확인하세요.", "Не удалось воспроизвести образец. Проверьте устройство воспроизведения по умолчанию."],
    "Voice end to subtitle paint (latest / P50 / P95, ms)": ["语音结束到字幕绘制（最近 / P50 / P95，毫秒）", "発話終了から字幕描画まで（直近 / P50 / P95、ミリ秒）", "발화 종료부터 자막 표시까지(최근 / P50 / P95, 밀리초)", "От конца речи до отрисовки субтитров (последнее / P50 / P95, мс)"],
    "Download source": ["下载来源", "ダウンロード元", "다운로드 출처", "Источник загрузки"],
    "Cancel download": ["取消下载", "ダウンロードを中止", "다운로드 취소", "Отменить загрузку"],
    "Download cancelled. Choose a source and retry.": ["下载已取消，可切换来源后重试。", "ダウンロードを中止しました。ダウンロード元を選んで再試行してください。", "다운로드를 취소했습니다. 다운로드 출처를 선택한 후 다시 시도하세요.", "Загрузка отменена. Выберите источник и повторите попытку."],
    "China mirror (GitCode)": ["国内镜像（GitCode）", "中国向けミラー（GitCode）", "중국 미러 (GitCode)", "Зеркало в Китае (GitCode)"],
    "Cannot identify this edition. Open Downloads to update manually.": [
        "无法识别当前安装包类型，请打开下载页手动更新。",
        "エディションを識別できません。ダウンロードページから手動で更新してください。",
        "설치된 에디션을 확인할 수 없습니다. 다운로드 페이지에서 수동으로 업데이트하세요.",
        "Не удалось определить редакцию. Откройте страницу загрузки и обновите приложение вручную."
    ],
    "Language usage contains only source/target language codes, mode and success/failure counts. It follows the same Full statistics switch, with no separate opt-in.": [
        "语言使用统计仅包含源/目标语言代码、模式及成功失败计数，跟随同一个详细统计开关，无需单独启用。",
        "言語使用統計は入力・出力言語コード、モード、成功・失敗件数のみです。詳細統計と同じスイッチに従い、別途の有効化は不要です。",
        "언어 사용 통계에는 원본·목표 언어 코드, 모드, 성공·실패 횟수만 포함됩니다. 상세 통계와 같은 스위치를 따르며 별도로 켤 필요가 없습니다.",
        "Статистика языков содержит только коды исходного и целевого языков, режим и число успехов/ошибок. Управляется общим переключателем подробной статистики, без отдельного включения."
    ],
    "You may disable Full in Settings. This stops future Full reporting, but does not disable Basic or local statistics and cannot recall an already sent request. Re-enabling Full starts a new identifier without backfilling disabled-period data. Language counts refine existing numeric usage statistics under consent version 3; historical disabled and unknown choices remain unchanged.": [
        "可以随时在设置中关闭详细统计，停止后续详细统计上报；基础统计和本地统计继续运行。已发出的请求无法撤回。再次开启详细统计使用新标识，不补传关闭期间数据。语言计数是现有数值使用统计的细分，保持授权版本 3；历史关闭或未知状态不变。",
        "設定で詳細統計を無効にできます。以後の詳細統計の送信は停止しますが、基本統計とローカル統計は続き、送信済みのリクエストは取り消せません。再度有効にすると新しい識別子を使い、無効期間のデータは補完送信しません。言語別件数は同意バージョン3の既存の数値統計の内訳です。以前の無効・未選択の状態は維持します。",
        "설정에서 상세 통계를 끌 수 있습니다. 이후 전송은 중지되지만 기본·로컬 통계는 유지되며 이미 보낸 요청은 취소할 수 없습니다. 다시 켜면 새 식별자를 사용하고 꺼진 기간의 데이터를 소급 전송하지 않습니다. 언어별 횟수는 동의 버전3의 기존 수치 통계를 세분화한 것입니다. 기존 비활성·미선택 상태는 유지됩니다.",
        "Подробную статистику можно отключить в настройках. Будущая отправка прекратится, но базовая и локальная статистика сохранятся; уже отправленный запрос отозвать нельзя. Повторное включение создаёт новый идентификатор без досылки данных за отключённый период. Языковые счётчики уточняют существующую числовую статистику в рамках согласия версии3; прежние отключённые и неопределённые состояния сохраняются."
    ],
    "Beta: speech recognition and translation quality are still being improved.": [
        "Beta：语音识别与译文质量仍在优化。",
        "Beta：音声認識と翻訳品質は引き続き改善中です。",
        "Beta: 음성 인식과 번역 품질은 계속 개선 중입니다.",
        "Beta: распознавание речи и качество перевода ещё улучшаются."
    ],
    "Beta: speech recognition for this language is still being improved.": [
        "Beta：该语言的语音识别仍在优化。",
        "Beta：この言語の音声認識は引き続き改善中です。",
        "Beta: 이 언어의 음성 인식은 계속 개선 중입니다.",
        "Beta: распознавание речи на этом языке ещё улучшается."
    ],
    "Beta: translation quality for this language is still being improved.": [
        "Beta：该语言的译文质量仍在优化。",
        "Beta：この言語の翻訳品質は引き続き改善中です。",
        "Beta: 이 언어의 번역 품질은 계속 개선 중입니다.",
        "Beta: качество перевода на этот язык ещё улучшается."
    ],
    "Overall remaining time is not available yet": [
        "总剩余时间暂无法估算",
        "全体の残り時間はまだ計算できません",
        "전체 남은 시간은 아직 계산할 수 없습니다",
        "Общее оставшееся время пока неизвестно"
    ],
    "Current file downloaded: {0}": [
        "当前文件已下载: {0}",
        "現在のファイルのダウンロード済み: {0}",
        "현재 파일 다운로드됨: {0}",
        "Загружено для текущего файла: {0}"
    ],
    "Elapsed {0}s": [
        "已用 {0}s",
        "経過 {0}秒",
        "경과 {0}초",
        "Прошло {0}с"
    ],
    "About {0}s remaining": [
        "预计剩余约 {0}s",
        "残り約 {0}秒",
        "남은 시간 약 {0}초",
        "Осталось примерно {0}с"
    ],
    "Estimating remaining time": [
        "正在估算剩余时间",
        "残り時間を計算中",
        "남은 시간 계산 중",
        "Расчёт оставшегося времени"
    ],
    "Switching speech model: {0}": [
        "正在切换识别模型：{0}",
        "音声認識モデルを切り替え中: {0}",
        "음성 인식 모델 전환 중: {0}",
        "Переключение модели распознавания: {0}"
    ],
    "Checking speech model: {0}": [
        "正在检查识别模型：{0}",
        "音声認識モデルを確認中: {0}",
        "음성 인식 모델 확인 중: {0}",
        "Проверка модели распознавания: {0}"
    ],
    "Downloading speech model: {0}": [
        "正在下载识别模型：{0}",
        "音声認識モデルをダウンロード中: {0}",
        "음성 인식 모델 다운로드 중: {0}",
        "Загрузка модели распознавания: {0}"
    ],
    "Model cache ready: {0}": [
        "模型缓存已就绪：{0}",
        "モデルキャッシュの準備完了: {0}",
        "모델 캐시 준비 완료: {0}",
        "Кэш модели готов: {0}"
    ],
    "Loading speech model: {0}": [
        "正在加载识别模型：{0}",
        "音声認識モデルを読み込み中: {0}",
        "음성 인식 모델 로딩 중: {0}",
        "Подготовка модели распознавания: {0}"
    ],
    "Speech model ready: {0}": [
        "识别模型已就绪：{0}",
        "音声認識モデルの準備完了: {0}",
        "음성 인식 모델 준비 완료: {0}",
        "Модель распознавания готова: {0}"
    ],
    "Speech model preparation failed: {0}": [
        "识别模型准备失败：{0}",
        "音声認識モデルの準備に失敗: {0}",
        "음성 인식 모델 준비 실패: {0}",
        "Не удалось подготовить модель распознавания: {0}"
    ],
    "The cache will be checked and the model downloaded or loaded automatically. Please wait.": [
        "将自动检查缓存并下载或加载模型，请稍候。",
        "キャッシュを確認し、モデルを自動でダウンロードまたは読み込みます。しばらくお待ちください。",
        "캐시를 확인한 후 모델을 자동으로 다운로드하거나 로드합니다. 잠시 기다려 주세요.",
        "Кэш будет проверен, а модель автоматически загружена или подготовлена. Подождите."
    ],
    "Speech recognition is temporarily unavailable during the model download.": [
        "模型下载期间，语音识别暂不可用。",
        "モデルのダウンロード中は音声認識を一時的に利用できません。",
        "모델 다운로드 중에는 음성 인식을 일시적으로 사용할 수 없습니다.",
        "Во время загрузки модели распознавание речи временно недоступно."
    ],
    "Loading the recognition engine; please wait.": [
        "正在加载识别引擎，请稍候。",
        "認識エンジンを読み込み中です。しばらくお待ちください。",
        "인식 엔진을 로드하고 있습니다. 잠시 기다려 주세요.",
        "Подготавливается движок распознавания. Подождите."
    ],
    "You can continue playing audio.": [
        "可以继续播放语音。",
        "音声の再生を続けられます。",
        "음성 재생을 계속할 수 있습니다.",
        "Можно продолжить воспроизведение аудио."
    ],
    "Check the network, download source or recognition device, then retry.": [
        "请检查网络、下载源或识别设备后重试。",
        "ネットワーク、ダウンロード元、認識デバイスを確認して再試行してください。",
        "네트워크, 다운로드 소스 또는 인식 장치를 확인한 후 다시 시도해 주세요.",
        "Проверьте сеть, источник загрузки или устройство распознавания и повторите попытку."
    ],
    "\nAPI: Google Cloud Translation Basic v2": [
        "\n接口: Google Cloud Translation Basic v2",
        "\nAPI: Google Cloud Translation Basic v2",
        "\nAPI: Google Cloud Translation Basic v2",
        "\nAPI: Google Cloud Translation Basic v2"
    ],
    "\nDetection detail: {0}": [
        "\n检测详情: {0}",
        "\n検出詳細: {0}",
        "\n감지 정보: {0}",
        "\nСведения об обнаружении: {0}"
    ],
    "\nDiagnostic: {0}": [
        "\n诊断: {0}",
        "\n診断: {0}",
        "\n진단: {0}",
        "\nДиагностика: {0}"
    ],
    "\nLocal English-Chinese translation; no API key needed": [
        "\n本地中英双向翻译，无需 API Key",
        "\n英語・中国語のローカル翻訳。APIキー不要",
        "\n로컬 영어·중국어 번역, API 키 불필요",
        "\nЛокальный перевод между английским и китайским; ключ API не нужен"
    ],
    "\nModel: {0}\nEndpoint: {1}": [
        "\n模型: {0}\n兼容地址: {1}",
        "\nモデル: {0}\nエンドポイント: {1}",
        "\n모델: {0}\n엔드포인트: {1}",
        "\nМодель: {0}\nАдрес API: {1}"
    ],
    " Use the overlay’s Mobile QR Code to view translations on your phone.": [
        " 可通过浮窗的手机二维码，用手机查看翻译结果。",
        " 浮動ウィンドウのモバイル用QRコードから、スマートフォンで翻訳を確認できます。",
        " 오버레이의 모바일 QR 코드로 휴대폰에서 번역을 볼 수 있습니다.",
        " Используйте QR-код в оверлее, чтобы читать перевод на телефоне."
    ],
    "## VoxGo Feedback": [
        "## VoxGo Feedback",
        "## VoxGo フィードバック",
        "## VoxGo 피드백",
        "## Отзыв о VoxGo"
    ],
    "### Actual Result": [
        "### Actual Result",
        "### 実際の結果",
        "### 실제 결과",
        "### Фактический результат"
    ],
    "### Basic Info": [
        "### Basic Info",
        "### 基本情報",
        "### 기본 정보",
        "### Основные сведения"
    ],
    "### Current Settings": [
        "### Current Settings",
        "### 現在の設定",
        "### 현재 설정",
        "### Текущие настройки"
    ],
    "### Expected Result": [
        "### Expected Result",
        "### 期待する結果",
        "### 기대 결과",
        "### Ожидаемый результат"
    ],
    "### Latest Latency": [
        "### Latest Latency",
        "### 直近の遅延",
        "### 최근 지연 시간",
        "### Последние задержки"
    ],
    "### Problem Type": [
        "### Problem Type",
        "### 問題の種類",
        "### 문제 유형",
        "### Тип проблемы"
    ],
    "### Recognition Runtime": [
        "### Recognition Runtime",
        "### 音声認識の実行情報",
        "### 음성 인식 실행 정보",
        "### Параметры распознавания"
    ],
    "### Reproduction Steps": [
        "### Reproduction Steps",
        "### 再現手順",
        "### 재현 단계",
        "### Шаги воспроизведения"
    ],
    "&Abort": [
        "中止",
        "中止(&A)",
        "중단(&A)",
        "Прервать"
    ],
    "&Add to Custom Colors": [
        "添加到自定义颜色",
        "カスタムカラーに追加(&A)",
        "사용자 지정 색에 추가(&A)",
        "Добавить в дополнительные цвета"
    ],
    "&Apply": [
        "应用",
        "適用(&A)",
        "적용(&A)",
        "Применить"
    ],
    "&Basic colors": [
        "基本颜色",
        "基本色(&B)",
        "기본 색(&B)",
        "Основные цвета"
    ],
    "&Cancel": [
        "取消",
        "キャンセル(&C)",
        "취소(&C)",
        "Отмена"
    ],
    "&Close": [
        "关闭",
        "閉じる(&C)",
        "닫기(&C)",
        "Закрыть"
    ],
    "&Custom colors": [
        "自定义颜色",
        "カスタムカラー(&C)",
        "사용자 지정 색(&C)",
        "Дополнительные цвета"
    ],
    "&Discard": [
        "不保存",
        "破棄(&D)",
        "버리기(&D)",
        "Не сохранять"
    ],
    "&Ignore": [
        "忽略",
        "無視(&I)",
        "무시(&I)",
        "Пропустить"
    ],
    "&No": [
        "否",
        "いいえ(&N)",
        "아니요(&N)",
        "Нет"
    ],
    "&OK": [
        "确定",
        "OK(&O)",
        "확인(&O)",
        "ОК"
    ],
    "&Open": [
        "打开",
        "開く(&O)",
        "열기(&O)",
        "Открыть"
    ],
    "&Retry": [
        "重试",
        "再試行(&R)",
        "다시 시도(&R)",
        "Повторить"
    ],
    "&Save": [
        "保存",
        "保存(&S)",
        "저장(&S)",
        "Сохранить"
    ],
    "&Yes": [
        "是",
        "はい(&Y)",
        "예(&Y)",
        "Да"
    ],
    "- Bluetooth headset: yes / no": [
        "- Bluetooth headset: yes / no",
        "- Bluetoothヘッドセット: 使用 / 不使用",
        "- 블루투스 헤드셋: 예 / 아니요",
        "- Bluetooth-гарнитура: да / нет"
    ],
    "- Candidate labels: {0}": [
        "- Candidate labels: {0}",
        "- 候補ラベル: {0}",
        "- 후보 레이블: {0}",
        "- Метки кандидата: {0}"
    ],
    "- Debug mode: {0}": [
        "- Debug mode: {0}",
        "- デバッグモード: {0}",
        "- 디버그 모드: {0}",
        "- Режим отладки: {0}"
    ],
    "- English fast path allowed: {0}": [
        "- English fast path allowed: {0}",
        "- 英語高速パスの許可: {0}",
        "- 영어 빠른 경로 허용: {0}",
        "- Быстрый путь английского разрешён: {0}"
    ],
    "- English fast path ready: {0}": [
        "- English fast path ready: {0}",
        "- 英語高速パスの準備完了: {0}",
        "- 영어 빠른 경로 준비됨: {0}",
        "- Быстрый путь английского готов: {0}"
    ],
    "- Game:": [
        "- Game:",
        "- ゲーム名:",
        "- 게임:",
        "- Игра:"
    ],
    "- Model: {0}": [
        "- Model: {0}",
        "- モデル: {0}",
        "- 모델: {0}",
        "- Модель: {0}"
    ],
    "- Open the download page for details": [
        "- 查看下载页面了解更新内容",
        "- 詳細はダウンロードページをご覧ください",
        "- 자세한 내용은 다운로드 페이지를 확인하세요",
        "- Подробности на странице загрузки"
    ],
    "- Overlay update: {0} ms": [
        "- Overlay update: {0} ms",
        "- 浮動ウィンドウ更新: {0} ms",
        "- 오버레이 갱신: {0} ms",
        "- Обновление оверлея: {0} мс"
    ],
    "- Package: Lite / Full (keep the one you used)": [
        "- Package: Lite / Full (keep the one you used)",
        "- パッケージ: Lite / Full（使用した方を残してください）",
        "- 패키지: Lite / Full (사용한 항목만 남기세요)",
        "- Пакет: Lite / Full (оставьте использованный)"
    ],
    "- Queue wait: {0} ms": [
        "- Queue wait: {0} ms",
        "- キュー待機: {0} ms",
        "- 대기열 대기: {0} ms",
        "- Ожидание в очереди: {0} мс"
    ],
    "- Recognition device (configured): {0}": [
        "- Recognition device (configured): {0}",
        "- 設定された認識デバイス: {0}",
        "- 설정된 인식 장치: {0}",
        "- Устройство распознавания в настройках: {0}"
    ],
    "- Recognition: {0} ms": [
        "- Recognition: {0} ms",
        "- 音声認識: {0} ms",
        "- 음성 인식: {0} ms",
        "- Распознавание: {0} мс"
    ],
    "- Response mode: {0}": [
        "- Response mode: {0}",
        "- 応答モード: {0}",
        "- 응답 모드: {0}",
        "- Режим отклика: {0}"
    ],
    "- Segment voice / total: {0} ms / {1} ms": [
        "- Segment voice / total: {0} ms / {1} ms",
        "- 区間の音声 / 全体: {0} ms / {1} ms",
        "- 구간 음성 / 전체: {0} ms / {1} ms",
        "- Речь / весь фрагмент: {0} мс / {1} мс"
    ],
    "- Startup failed / no sound / sound but no subtitles / inaccurate recognition / slow translation / mobile mirror failed / other": [
        "- Startup failed / no sound / sound but no subtitles / inaccurate recognition / slow translation / mobile mirror failed / other",
        "- 起動失敗 / 音声なし / 音声はあるが字幕なし / 認識精度 / 翻訳が遅い / モバイル表示失敗 / その他",
        "- 시작 실패 / 소리 없음 / 소리는 있으나 자막 없음 / 부정확한 인식 / 느린 번역 / 모바일 표시 실패 / 기타",
        "- Ошибка запуска / нет звука / звук есть, субтитров нет / неточное распознавание / медленный перевод / ошибка трансляции на телефон / другое"
    ],
    "- Total: {0} ms": [
        "- Total: {0} ms",
        "- 合計: {0} ms",
        "- 전체: {0} ms",
        "- Всего: {0} мс"
    ],
    "- Translation provider: {0}": [
        "- Translation provider: {0}",
        "- 翻訳サービス: {0}",
        "- 번역 서비스: {0}",
        "- Сервис перевода: {0}"
    ],
    "- Translation: {0} ms": [
        "- Translation: {0} ms",
        "- 翻訳: {0} ms",
        "- 번역: {0} ms",
        "- Перевод: {0} мс"
    ],
    "- Tray / shutdown / recent error code: not recorded": [
        "- Tray / shutdown / recent error code: not recorded",
        "- トレイ / 終了 / 直近のエラーコード: 記録なし",
        "- 트레이 / 종료 / 최근 오류 코드: 기록 없음",
        "- Трей / завершение / последний код ошибки: не записано"
    ],
    "- VoxGo version: {0}": [
        "- VoxGo version: {0}",
        "- VoxGoバージョン: {0}",
        "- VoxGo 버전: {0}",
        "- Версия VoxGo: {0}"
    ],
    "- Whisper CPU threads: {0}": [
        "- Whisper CPU threads: {0}",
        "- Whisper CPUスレッド: {0}",
        "- Whisper CPU 스레드: {0}",
        "- Потоки CPU Whisper: {0}"
    ],
    "- Whisper compute type: {0}": [
        "- Whisper compute type: {0}",
        "- Whisper計算形式: {0}",
        "- Whisper 연산 형식: {0}",
        "- Тип вычислений Whisper: {0}"
    ],
    "- Whisper device: {0}": [
        "- Whisper device: {0}",
        "- Whisperデバイス: {0}",
        "- Whisper 장치: {0}",
        "- Устройство Whisper: {0}"
    ],
    "- Whisper model: {0}": [
        "- Whisper model: {0}",
        "- Whisperモデル: {0}",
        "- Whisper 모델: {0}",
        "- Модель Whisper: {0}"
    ],
    "- Windows version: {0} {1}": [
        "- Windows version: {0} {1}",
        "- Windowsバージョン: {0} {1}",
        "- Windows 버전: {0} {1}",
        "- Версия Windows: {0} {1}"
    ],
    "...Translating": [
        "...正在翻译",
        "...翻訳中",
        "...번역 중",
        "...Перевод"
    ],
    "API Key created after enabling Cloud Translation API in a Google Cloud project": [
        "Google Cloud 项目中启用 Cloud Translation API 后创建的 API Key",
        "Google CloudプロジェクトでCloud Translation APIを有効にして作成したAPIキー",
        "Google Cloud 프로젝트에서 Cloud Translation API를 활성화한 후 만든 API 키",
        "Ключ API, созданный после включения Cloud Translation API в проекте Google Cloud"
    ],
    "API Key for SiliconFlow, DeepSeek, Qwen, GLM, or a local compatible service; leave blank when your local service does not need it": [
        "硅基流动、DeepSeek、Qwen、GLM 或本地兼容服务的 API Key；本地服务不需要时可留空",
        "SiliconFlow、DeepSeek、Qwen、GLM、またはローカル互換サービスのAPIキー。ローカルサービスで不要な場合は空欄にできます",
        "SiliconFlow, DeepSeek, Qwen, GLM 또는 로컬 호환 서비스의 API 키입니다. 로컬 서비스에서 필요하지 않으면 비워 두세요",
        "Ключ API для SiliconFlow, DeepSeek, Qwen, GLM или локального совместимого сервиса; оставьте пустым, если локальному сервису ключ не нужен"
    ],
    "API Test": [
        "接口测试",
        "APIテスト",
        "API 테스트",
        "Проверка API"
    ],
    "API provider returned an error": [
        "API 服务商返回错误",
        "APIサービスがエラーを返しました",
        "API 서비스가 오류를 반환했습니다",
        "Сервис API вернул ошибку"
    ],
    "Abort": [
        "中止",
        "中止",
        "중단",
        "Прервать"
    ],
    "About": [
        "关于",
        "このアプリについて",
        "정보",
        "О программе"
    ],
    "Accurate": [
        "Accurate",
        "高精度",
        "정확",
        "Точный"
    ],
    "Advanced": [
        "高级",
        "詳細設定",
        "고급",
        "Дополнительно"
    ],
    "After downloading, click Install and Restart. Settings and models are preserved.": [
        "下载完成后点击安装并重启，保留配置和模型。",
        "ダウンロード後に「インストールして再起動」を押してください。設定とモデルは保持されます。",
        "다운로드 후 설치 및 다시 시작을 누르세요. 설정과 모델은 유지됩니다.",
        "После загрузки нажмите «Установить и перезапустить». Настройки и модели сохранятся."
    ],
    "An NVIDIA GPU was detected. The CUDA runtime is downloading in the background. Restart VoxGo after it finishes to enable GPU.": [
        "已检测到 NVIDIA 显卡，CUDA 运行库正在后台下载。完成后重启 VoxGo 即可启用 GPU。",
        "NVIDIA GPUを検出しました。CUDAランタイムをバックグラウンドでダウンロードしています。完了後にVoxGoを再起動するとGPUが有効になります。",
        "NVIDIA GPU를 감지했습니다. CUDA 런타임을 백그라운드에서 다운로드 중입니다. 완료 후 VoxGo를 다시 시작하면 GPU가 활성화됩니다.",
        "Обнаружена NVIDIA GPU. Среда CUDA загружается в фоне. После завершения перезапустите VoxGo, чтобы включить GPU."
    ],
    "An open-source tool for PC games, Discord voice, and live captions, with system audio capture, Whisper ASR, overlay subtitles, and mobile mirroring.": [
        "面向 PC 游戏、Discord 语音和直播字幕的开源工具，支持系统声音捕获、Whisper 识别、翻译浮窗和手机端同步。",
        "PCゲーム、Discord通話、ライブ字幕向けのオープンソースツールです。システム音声の取得、Whisper音声認識、字幕のオーバーレイ表示、スマートフォンへのミラーリングに対応します。",
        "PC 게임, Discord 음성 및 실시간 자막을 위한 오픈 소스 도구입니다. 시스템 오디오 캡처, Whisper 음성 인식, 자막 오버레이 및 모바일 미러링을 지원합니다.",
        "Открытый инструмент для ПК-игр, голосового общения в Discord и живых субтитров: захват системного звука, распознавание Whisper, оверлей и трансляция на телефон."
    ],
    "App": [
        "软件",
        "アプリ",
        "앱",
        "Приложение"
    ],
    "Appearance": [
        "外观",
        "外観",
        "모양",
        "Внешний вид"
    ],
    "Apply": [
        "应用",
        "適用",
        "적용",
        "Применить"
    ],
    "Ask every time": [
        "每次询问",
        "毎回確認する",
        "매번 묻기",
        "Спрашивать каждый раз"
    ],
    "Audio Chunk": [
        "音频块",
        "音声ブロック",
        "오디오 블록",
        "Аудиоблок"
    ],
    "Audio Device": [
        "音频设备",
        "音声デバイス",
        "오디오 장치",
        "Аудиоустройство"
    ],
    "Audio Test": [
        "音频测试",
        "音声テスト",
        "오디오 테스트",
        "Проверка звука"
    ],
    "Audio block length; smaller blocks respond faster but increase CPU and segmentation work": [
        "单个音频块长度；越小响应越快，CPU/切段压力越高",
        "音声ブロックの長さ。短いほど応答は速くなりますが、CPUと区間分割の負荷が増えます",
        "오디오 블록 길이입니다. 짧을수록 응답이 빠르지만 CPU 및 구간 분할 부하가 늘어납니다",
        "Длина аудиоблока: меньшие блоки ускоряют отклик, но повышают нагрузку на CPU и сегментацию"
    ],
    "Audio buffered before speech starts; too little may lose the beginning": [
        "开始说话前保留的缓冲，太小可能丢句首",
        "発話開始前に保持する音声。短すぎると文頭が欠けることがあります",
        "발화 시작 전에 보관하는 오디오입니다. 너무 짧으면 문장 시작이 누락될 수 있습니다",
        "Аудиобуфер перед началом речи; слишком короткий может потерять начало фразы"
    ],
    "Audio capture is connected again.": [
        "已重新连接音频设备。",
        "音声デバイスに再接続しました。",
        "오디오 장치에 다시 연결했습니다.",
        "Захват звука снова подключён."
    ],
    "Audio capture not started": [
        "音频采集未启动",
        "音声キャプチャが開始されていません",
        "오디오 캡처가 시작되지 않음",
        "Захват звука не запущен"
    ],
    "Audio capture restarted": [
        "音频捕获已重启",
        "音声キャプチャを再開しました",
        "오디오 캡처 다시 시작됨",
        "Захват звука перезапущен"
    ],
    "Audio capture started": [
        "音频捕获已启动",
        "音声キャプチャを開始しました",
        "오디오 캡처 시작됨",
        "Захват звука запущен"
    ],
    "Audio device is recovering. Please test again shortly.": [
        "音频设备正在恢复，请稍后再测试。",
        "音声デバイスを復旧中です。しばらくしてから再度テストしてください。",
        "오디오 장치를 복구 중입니다. 잠시 후 다시 테스트하세요.",
        "Аудиоустройство восстанавливается. Повторите проверку чуть позже."
    ],
    "Audio device recovery failed": [
        "音频设备恢复失败",
        "音声デバイスの復旧に失敗しました",
        "오디오 장치 복구 실패",
        "Не удалось восстановить аудиоустройство"
    ],
    "Audio device restored": [
        "音频设备已恢复",
        "音声デバイスが復旧しました",
        "오디오 장치 복구됨",
        "Аудиоустройство восстановлено"
    ],
    "Audio read failed: {0}": [
        "音频读取失败：{0}",
        "音声の読み取りに失敗しました: {0}",
        "오디오 읽기 실패: {0}",
        "Ошибка чтения звука: {0}"
    ],
    "Audio test failed: {0}": [
        "音频测试失败：{0}",
        "音声テストに失敗しました: {0}",
        "오디오 테스트 실패: {0}",
        "Ошибка проверки звука: {0}"
    ],
    "Audio test has not stopped. Please try again.": [
        "音频测试尚未停止，请重试。",
        "音声テストがまだ停止していません。再度お試しください。",
        "오디오 테스트가 아직 중지되지 않았습니다. 다시 시도하세요.",
        "Проверка звука ещё не остановлена. Повторите попытку."
    ],
    "Audio test stopped while the device was recovering.": [
        "音频测试已因设备恢复停止。",
        "デバイスの復旧に伴い音声テストを停止しました。",
        "장치 복구로 오디오 테스트가 중지되었습니다.",
        "Проверка звука остановлена из-за восстановления устройства."
    ],
    "Auto detect (GPU first)": [
        "自动检测（GPU 优先）",
        "自動検出（GPU優先）",
        "자동 감지(GPU 우선)",
        "Автоопределение (сначала GPU)"
    ],
    "Auto select": [
        "自动选择",
        "自動選択",
        "자동 선택",
        "Автоматически"
    ],
    "Automatic checks: {0}\nChannel: {1}": [
        "自动检查: {0}\n通道: {1}",
        "自動確認: {0}\nチャンネル: {1}",
        "자동 확인: {0}\n채널: {1}",
        "Автопроверка: {0}\nКанал: {1}"
    ],
    "Automatic installation is unavailable in source mode. Use the download page.": [
        "源码运行不支持自动安装，请通过下载页获取新版。",
        "ソース実行では自動インストールを利用できません。ダウンロードページをご利用ください。",
        "소스 실행에서는 자동 설치를 사용할 수 없습니다. 다운로드 페이지를 이용하세요.",
        "При запуске из исходного кода автоустановка недоступна. Используйте страницу загрузки."
    ],
    "Automatic update checks are disabled": [
        "已关闭自动检查更新",
        "自動更新確認は無効です",
        "자동 업데이트 확인이 비활성화됨",
        "Автопроверка обновлений отключена"
    ],
    "Back": [
        "上一步",
        "戻る",
        "이전",
        "Назад"
    ],
    "Background Opacity": [
        "背景透明度",
        "背景の不透明度",
        "배경 불투명도",
        "Непрозрачность фона"
    ],
    "Balanced": [
        "Balanced",
        "バランス",
        "균형",
        "Сбалансированный"
    ],
    "Basic statistics are always enabled to count daily active installations, using a daily identifier that is not linked across days. Optional Full statistics include classic and cinema subtitle counts, CPU or GPU recognition, and whether English-only mode was enabled and used. You can turn Full off at any time. Neither includes audio, recognized text or translations.": [
        "基础统计始终启用，用于统计每日活跃安装数，使用不跨日关联的每日标识。可选的详细统计包含经典浮窗和电影字幕的译文条数、实际识别设备（CPU 或 GPU），以及是否开启纯英文环境、是否用英文专用模型完成识别。你可以随时关闭。均不包含语音、识别或翻译内容。",
        "基本統計は日をまたいで関連付けない識別子で、その日のアクティブなインストール数を集計します。任意の詳細統計では通常・映画字幕の表示件数、認識に使った CPU・GPU の種別、英語専用モードの有効化と英語専用モデルの使用有無を記録します。詳細統計はいつでも無効にできます。音声、認識テキスト、翻訳内容は含まれません。",
        "기본 통계는 날짜 간에 연결되지 않는 일일 식별자로 일일 활성 설치 수를 집계합니다. 선택 사항인 상세 통계에는 클래식·영화 자막 수, 인식에 사용한 CPU 또는 GPU 유형, 영어 전용 설정과 영어 전용 모델의 실제 사용 여부가 포함됩니다. 언제든지 상세 통계를 끌 수 있으며 음성, 인식 텍스트 및 번역 내용은 포함되지 않습니다.",
        "Базовая статистика учитывает активные установки по идентификатору, который меняется каждый день. Подробная статистика включает число обычных и киносубтитров, тип устройства распознавания (CPU или GPU), включение английского режима и использование англоязычной модели. Её можно отключить в любой момент. Аудио, распознанный текст и переводы не передаются."
    ],
    "Beta": [
        "Beta",
        "ベータ",
        "베타",
        "Бета"
    ],
    "Bilingual Display": [
        "双语对照",
        "対訳表示",
        "이중 언어 표시",
        "Двуязычный показ"
    ],
    "CPU": [
        "CPU",
        "CPU",
        "CPU",
        "CPU"
    ],
    "CPU is the default for Game Performance. Choose NVIDIA GPU / CUDA manually for non-game or experimental high-performance hardware mode; GPU recognition can disturb frame time when the game is near full GPU load.": [
        "自动检测会优先尝试 NVIDIA GPU，失败后降级 CPU；GPU 在游戏显卡接近满载时可能造成帧时间波动。极速/游戏性能模式会改用 CPU 低资源档。",
        "ゲーム性能モードではCPUが既定です。NVIDIA GPU / CUDAはゲーム以外、または高性能環境での実験用に手動で選択してください。ゲームがGPUをほぼ使い切っている場合、GPU認識はフレーム時間に影響することがあります。",
        "게임 성능 모드의 기본값은 CPU입니다. NVIDIA GPU / CUDA는 게임 외 용도나 고성능 하드웨어 실험 시 수동으로 선택하세요. 게임이 GPU를 거의 모두 사용하면 GPU 인식이 프레임 시간에 영향을 줄 수 있습니다.",
        "В игровом режиме по умолчанию используется CPU. NVIDIA GPU / CUDA выбирайте вручную для неигрового использования или экспериментов на мощном оборудовании. При почти полной загрузке GPU игрой распознавание на GPU может ухудшать время кадра."
    ],
    "CUDA DLLs were installed to:\n{0}\nRestart VoxGo to enable NVIDIA GPU recognition.": [
        "CUDA DLL 已安装到:\n{0}\n重启 VoxGo 后将启用 NVIDIA GPU 识别。",
        "CUDA DLLを次の場所にインストールしました:\n{0}\nNVIDIA GPU認識を有効にするにはVoxGoを再起動してください。",
        "CUDA DLL을 다음 위치에 설치했습니다:\n{0}\nNVIDIA GPU 인식을 활성화하려면 VoxGo를 다시 시작하세요.",
        "Библиотеки CUDA установлены в:\n{0}\nПерезапустите VoxGo для распознавания на NVIDIA GPU."
    ],
    "CUDA Runtime Download Failed": [
        "CUDA 运行库下载失败",
        "CUDAランタイムのダウンロードに失敗しました",
        "CUDA 런타임 다운로드 실패",
        "Ошибка загрузки среды CUDA"
    ],
    "CUDA Runtime Downloading": [
        "CUDA 运行库下载中",
        "CUDAランタイムをダウンロード中",
        "CUDA 런타임 다운로드 중",
        "Загрузка среды CUDA"
    ],
    "CUDA Runtime Installed": [
        "CUDA 运行库已安装",
        "CUDAランタイムをインストールしました",
        "CUDA 런타임 설치됨",
        "Среда CUDA установлена"
    ],
    "Cancel": [
        "取消",
        "キャンセル",
        "취소",
        "Отмена"
    ],
    "Check Your Game Audio": [
        "再确认能听到游戏声音",
        "ゲーム音声を確認",
        "게임 오디오 확인",
        "Проверьте звук игры"
    ],
    "Check Your Translation Provider": [
        "先确认翻译接口",
        "翻訳サービスを確認",
        "번역 서비스 확인",
        "Проверьте сервис перевода"
    ],
    "Check daily and download patches": [
        "每天检查并后台下载修订补丁",
        "毎日確認して修正パッチをダウンロード",
        "매일 확인하고 패치 다운로드",
        "Ежедневно проверять и скачивать исправления"
    ],
    "A patch is available. Enable automatic updates to download it.": [
        "有新补丁，开启自动更新即可后台下载。",
        "パッチがあります。自動更新を有効にするとダウンロードできます。",
        "새 패치가 있습니다. 자동 업데이트를 켜면 다운로드할 수 있습니다.",
        "Доступно исправление. Включите автоматические обновления для загрузки."
    ],
    "Patch ready for next launch.": [
        "补丁已就绪，下次打开时更新。",
        "次回の起動時にパッチを適用します。",
        "다음 실행 시 패치를 적용합니다.",
        "Исправление готово и будет установлено при следующем запуске."
    ],
    "Current version retained. Use the website link below for a full package.": [
        "已保留当前版本，可从下方官网链接下载完整包修复。",
        "現在のバージョンを維持しました。下の公式サイトから完全版を入手できます。",
        "현재 버전을 유지합니다. 아래 공식 사이트에서 전체 패키지를 받을 수 있습니다.",
        "Текущая версия сохранена. Полный пакет доступен по ссылке на сайт ниже."
    ],
    "Patch check failed. Retry or download the full package from the website.": [
        "补丁检查失败，可重试或从官网下载完整包。",
        "パッチを確認できませんでした。再試行するか、公式サイトから完全版を入手してください。",
        "패치 확인에 실패했습니다. 다시 시도하거나 공식 사이트에서 전체 패키지를 받으세요.",
        "Не удалось проверить исправление. Повторите попытку или скачайте полный пакет с сайта."
    ],
    "Check daily": [
        "每天自动检查",
        "毎日確認する",
        "매일 확인",
        "Проверять ежедневно"
    ],
    "Check failed: {0}": [
        "检查失败：{0}",
        "確認に失敗しました: {0}",
        "확인 실패: {0}",
        "Ошибка проверки: {0}"
    ],
    "Check for Updates": [
        "检查更新",
        "更新を確認",
        "업데이트 확인",
        "Проверить обновления"
    ],
    "Checking for updates...": [
        "正在检查更新...",
        "更新を確認中...",
        "업데이트 확인 중...",
        "Проверка обновлений..."
    ],
    "Checking the local cache": [
        "正在检查本地缓存",
        "ローカルキャッシュを確認中",
        "로컬 캐시 확인 중",
        "Проверка локального кэша"
    ],
    "Checking...": [
        "检查中...",
        "確認中...",
        "확인 중...",
        "Проверка..."
    ],
    "China mirror (HF-Mirror)": [
        "国内镜像（HF-Mirror）",
        "中国向けミラー（HF-Mirror）",
        "중국 미러(HF-Mirror)",
        "Зеркало в Китае (HF-Mirror)"
    ],
    "Chinese": [
        "中文",
        "中国語",
        "중국어",
        "Китайский"
    ],
    "Choose System audio or Loopback; a regular microphone usually cannot capture game audio": [
        "优先选择 [系统声音] 或 Loopback；普通麦克风通常录不到游戏声音",
        "システム音声またはLoopbackを選択してください。通常のマイクではゲーム音声を取得できないことがあります",
        "시스템 오디오 또는 Loopback을 선택하세요. 일반 마이크는 보통 게임 소리를 캡처하지 못합니다",
        "Выберите системный звук или Loopback; обычный микрофон обычно не захватывает звук игры"
    ],
    "Choose Your Interface Language": [
        "选择界面语言",
        "インターフェース言語を選択",
        "인터페이스 언어 선택",
        "Выберите язык интерфейса"
    ],
    "Choose the [System Audio] / Loopback device matching your headphones, speakers, HDMI, or USB audio output. A normal microphone usually cannot capture game audio.": [
        "优先选择和你正在用的耳机、扬声器、HDMI 或 USB 声卡同名的 [系统声音] / Loopback 设备。普通麦克风通常录不到游戏声音。",
        "ヘッドホン、スピーカー、HDMI、USB音声出力に対応する［システム音声］/ Loopbackデバイスを選択してください。通常のマイクではゲーム音声を取得できないことがあります。",
        "헤드폰, 스피커, HDMI 또는 USB 오디오 출력에 맞는 [시스템 오디오] / Loopback 장치를 선택하세요. 일반 마이크는 보통 게임 소리를 캡처하지 못합니다.",
        "Выберите [Системный звук] / Loopback для ваших наушников, колонок, HDMI или USB-аудиовыхода. Обычный микрофон обычно не захватывает звук игры."
    ],
    "Clear Subtitles": [
        "清空历史",
        "字幕をクリア",
        "자막 지우기",
        "Очистить субтитры"
    ],
    "Cleared": [
        "已清空",
        "クリアしました",
        "지워짐",
        "Очищено"
    ],
    "Click and press a hotkey": [
        "点击后按快捷键",
        "クリックしてショートカットキーを押す",
        "클릭한 후 단축키를 누르세요",
        "Нажмите и введите сочетание клавиш"
    ],
    "Close": [
        "关闭",
        "閉じる",
        "닫기",
        "Закрыть"
    ],
    "Close VoxGo": [
        "关闭 VoxGo",
        "VoxGoを閉じる",
        "VoxGo 닫기",
        "Закрыть VoxGo"
    ],
    "Close button": [
        "点击关闭按钮",
        "閉じるボタンの動作",
        "닫기 버튼 동작",
        "Действие кнопки закрытия"
    ],
    "Compact Mode": [
        "紧凑模式",
        "コンパクトモード",
        "간결 모드",
        "Компактный режим"
    ],
    "Compact overlay": [
        "紧凑浮窗",
        "コンパクト表示",
        "간결 오버레이",
        "Компактный оверлей"
    ],
    "Compatible Endpoint": [
        "兼容地址",
        "互換APIエンドポイント",
        "호환 API 엔드포인트",
        "Совместимый адрес API"
    ],
    "Configure and test your translation service before entering the game.": [
        "填写翻译服务信息并测试，确认可用后再进入游戏。",
        "ゲームを始める前に翻訳サービスを設定してテストしてください。",
        "게임을 시작하기 전에 번역 서비스를 설정하고 테스트하세요.",
        "Настройте и проверьте сервис перевода перед входом в игру."
    ],
    "Configure the service that will translate game voice, then test it before entering a game.": [
        "填写你准备用来翻译游戏语音的服务。测试成功后再进入游戏，少走一圈弯路。",
        "ゲーム音声を翻訳するサービスを設定し、ゲームを始める前にテストしてください。",
        "게임 음성을 번역할 서비스를 설정하고 게임에 들어가기 전에 테스트하세요.",
        "Настройте сервис перевода игрового голоса и проверьте его до начала игры."
    ],
    "Continuous speech exceeding this duration is cut into a segment; 4–8 seconds is recommended": [
        "连续有声超过这个时长会强制切成一段，推荐 4-8 秒",
        "連続音声がこの長さを超えると区間を分割します。推奨は4～8秒です",
        "연속 음성이 이 길이를 넘으면 구간을 나눕니다. 권장값은 4~8초입니다",
        "Непрерывная речь длиннее этого значения принудительно делится; рекомендуется 4–8 секунд"
    ],
    "Copy Diagnostics": [
        "复制诊断信息",
        "診断情報をコピー",
        "진단 정보 복사",
        "Копировать диагностику"
    ],
    "Copy the diagnostic template below into a GitHub Issue and add your own description.": [
        "复制下面的诊断模板，到 GitHub Issue 里补充问题描述。",
        "以下の診断テンプレートをGitHub Issueにコピーし、問題の説明を追加してください。",
        "아래 진단 양식을 GitHub Issue에 복사하고 문제 설명을 추가하세요.",
        "Скопируйте диагностический шаблон ниже в GitHub Issue и добавьте описание проблемы."
    ],
    "Copy translation": [
        "复制译文",
        "翻訳をコピー",
        "번역 복사",
        "Копировать перевод"
    ],
    "Could not release the model. Exit VoxGo and retry.": [
        "无法释放模型，请退出程序后重试。",
        "モデルを解放できませんでした。VoxGoを終了して再試行してください。",
        "모델을 해제하지 못했습니다. VoxGo를 종료하고 다시 시도하세요.",
        "Не удалось освободить модель. Закройте VoxGo и повторите попытку."
    ],
    "Current GPU: {0}\nGPU recognition requires NVIDIA CUDA. AMD/Intel GPUs are not supported. VoxGo kept the previous recognition device.": [
        "当前显卡: {0}\nGPU 识别模式需要 NVIDIA CUDA，AMD/Intel 显卡暂不支持。已保持原来的识别设备。",
        "現在のGPU: {0}\nGPU認識にはNVIDIA CUDAが必要です。AMD/Intel GPUは非対応です。元の認識デバイスを維持しました。",
        "현재 GPU: {0}\nGPU 인식에는 NVIDIA CUDA가 필요합니다. AMD/Intel GPU는 지원하지 않습니다. 기존 인식 장치를 유지했습니다.",
        "Текущая GPU: {0}\nДля распознавания на GPU нужна NVIDIA CUDA. AMD/Intel GPU не поддерживаются. Прежнее устройство сохранено."
    ],
    "Current device: ": [
        "当前设备：",
        "現在のデバイス: ",
        "현재 장치: ",
        "Текущее устройство: "
    ],
    "Current device: not tested": [
        "当前设备：未测试",
        "現在のデバイス: 未テスト",
        "현재 장치: 테스트 안 함",
        "Текущее устройство: не проверено"
    ],
    "Current selection: {0}\nRestart VoxGo to apply it.": [
        "当前选择: {0}\n重启程序后生效",
        "現在の選択: {0}\nVoxGoの再起動後に反映されます。",
        "현재 선택: {0}\nVoxGo를 다시 시작하면 적용됩니다.",
        "Текущий выбор: {0}\nПерезапустите VoxGo для применения."
    ],
    "Current translation provider": [
        "当前翻译方式",
        "現在の翻訳サービス",
        "현재 번역 서비스",
        "Текущий сервис перевода"
    ],
    "Current version: v{0}": [
        "当前版本：v{0}",
        "現在のバージョン: v{0}",
        "현재 버전: v{0}",
        "Текущая версия: v{0}"
    ],
    "Custom": [
        "Custom",
        "カスタム",
        "사용자 지정",
        "Пользовательский"
    ],
    "Custom Hugging Face Endpoint": [
        "自定义 Hugging Face Endpoint",
        "カスタムHugging Faceエンドポイント",
        "사용자 지정 Hugging Face 엔드포인트",
        "Свой адрес Hugging Face"
    ],
    "Custom mode is enabled.\nYou can adjust the recognition segmentation parameters below.": [
        "当前为自定义模式。\n可以调整下面的识别切段参数。",
        "カスタムモードが有効です。\n以下の音声区間分割パラメーターを調整できます。",
        "사용자 지정 모드가 활성화되었습니다.\n아래 음성 구간 분할 매개변수를 조정할 수 있습니다.",
        "Пользовательский режим включён.\nНиже можно настроить параметры сегментации речи."
    ],
    "Debug Mode": [
        "调试模式",
        "デバッグモード",
        "디버그 모드",
        "Режим отладки"
    ],
    "Description": [
        "说明",
        "説明",
        "설명",
        "Описание"
    ],
    "Directions involving Japanese/Korean/Russian require direct online translation with your own API key.": [
        "日/韩/俄相关方向仅支持在线直译，需自配 API Key。",
        "日・韓・露に関する方向はオンライン直接翻訳のみ対応し、ご自身のAPIキーが必要です。",
        "일본어·한국어·러시아어 관련 방향은 온라인 직접 번역만 지원하며 본인의 API 키가 필요합니다.",
        "Направления с японским, корейским и русским поддерживают только прямой онлайн-перевод с вашим ключом API."
    ],
    "Discard": [
        "不保存",
        "破棄",
        "버리기",
        "Не сохранять"
    ],
    "Download Offline Translation Model": [
        "下载离线翻译模型",
        "オフライン翻訳モデルをダウンロード",
        "오프라인 번역 모델 다운로드",
        "Загрузить модель офлайн-перевода"
    ],
    "Download Update": [
        "下载更新",
        "更新をダウンロード",
        "업데이트 다운로드",
        "Загрузить обновление"
    ],
    "Download failed. Switch the download source and retry: ": [
        "下载失败，请切换下载源后重试：",
        "ダウンロードに失敗しました。ダウンロード元を切り替えて再試行してください: ",
        "다운로드에 실패했습니다. 다운로드 소스를 바꾸고 다시 시도하세요: ",
        "Ошибка загрузки. Смените источник и повторите попытку: "
    ],
    "Download the local model, then test translation. No API key is needed.": [
        "下载本地模型后测试翻译，无需填写 API Key。",
        "ローカルモデルのダウンロード後に翻訳をテストできます。APIキーは不要です。",
        "로컬 모델을 다운로드한 후 번역을 테스트하세요. API 키는 필요하지 않습니다.",
        "Загрузите локальную модель, затем проверьте перевод. Ключ API не нужен."
    ],
    "Download timed out or the connection failed. Switch the download source and retry: ": [
        "下载超时或网络连接失败，请切换下载源后重试：",
        "ダウンロードがタイムアウトしたか接続に失敗しました。ダウンロード元を切り替えて再試行してください: ",
        "다운로드 시간이 초과되었거나 연결에 실패했습니다. 소스를 바꾸고 다시 시도하세요: ",
        "Истекло время загрузки или произошёл сбой соединения. Смените источник и повторите попытку: "
    ],
    "Downloaded: {0}": [
        "已下载: {0}",
        "ダウンロード済み: {0}",
        "다운로드됨: {0}",
        "Загружено: {0}"
    ],
    "Downloading and verifying the update…": [
        "正在下载并校验更新…",
        "更新をダウンロード・検証中…",
        "업데이트 다운로드 및 검증 중…",
        "Загрузка и проверка обновления…"
    ],
    "Downloading: {0} · {1} · elapsed {2}s · about {3}s left": [
        "下载中：{0} · {1} · 已用 {2}s · 剩余约 {3}s",
        "ダウンロード中: {0} · {1} · 経過 {2}秒 · 残り約 {3}秒",
        "다운로드 중: {0} · {1} · 경과 {2}초 · 남은 시간 약 {3}초",
        "Загрузка: {0} · {1} · прошло {2}с · осталось около {3}с"
    ],
    "Enable Compact Overlay": [
        "启用紧凑浮窗",
        "コンパクト表示を有効化",
        "간결 오버레이 켜기",
        "Включить компактный оверлей"
    ],
    "Enable compact overlay": [
        "启用紧凑浮窗",
        "コンパクト表示を有効化",
        "간결 오버레이 켜기",
        "Включить компактный оверлей"
    ],
    "Enable debug mode to record recognition, translation, and overlay latency": [
        "开启调试模式，记录最近一次识别、翻译和浮窗更新延迟",
        "デバッグモードで認識・翻訳・浮動ウィンドウの遅延を記録",
        "디버그 모드로 인식, 번역 및 오버레이 지연 기록",
        "Записывать задержки распознавания, перевода и оверлея в режиме отладки"
    ],
    "English": [
        "英语",
        "英語",
        "영어",
        "Английский"
    ],
    "English Fast Path": [
        "英文快路径",
        "英語高速パス",
        "영어 빠른 경로",
        "Быстрый путь английского"
    ],
    "English input only. This language uses multilingual Whisper; the saved English-only preference is preserved and ignored.": [
        "仅适用于英语输入。当前语言使用多语言 Whisper 模型；已保存的英文设置会保留，但不生效。",
        "英語入力専用です。この言語には多言語Whisperを使用します。保存された英語専用設定は保持されますが適用されません。",
        "영어 입력 전용입니다. 이 언어에는 다국어 Whisper를 사용하며 저장된 영어 전용 설정은 유지하되 적용하지 않습니다.",
        "Только для английского ввода. Для этого языка используется многоязычный Whisper; сохранённая настройка английской модели остаётся, но не применяется."
    ],
    "Enter an OpenAI-compatible endpoint; a full /chat/completions URL or a /v1 base URL both work": [
        "填写 OpenAI 兼容地址；可填完整 /chat/completions URL，也可填以 /v1 结尾的 base_url",
        "OpenAI互換APIアドレスを入力してください。/chat/completionsの完全URLと/v1で終わるベースURLの両方に対応します",
        "OpenAI 호환 API 주소를 입력하세요. 전체 /chat/completions URL과 /v1로 끝나는 기본 URL을 모두 지원합니다",
        "Введите совместимый с OpenAI адрес: полный URL /chat/completions или базовый URL с /v1"
    ],
    "Enter the model name required by your provider, such as tencent/Hunyuan-MT-7B, deepseek-chat, qwen-plus, or glm-4-flash": [
        "填写服务商要求的模型名，例如 tencent/Hunyuan-MT-7B、deepseek-chat、qwen-plus、glm-4-flash",
        "サービスが指定するモデル名を入力してください。例: tencent/Hunyuan-MT-7B、deepseek-chat、qwen-plus、glm-4-flash",
        "서비스에서 요구하는 모델 이름을 입력하세요. 예: tencent/Hunyuan-MT-7B, deepseek-chat, qwen-plus, glm-4-flash",
        "Введите имя модели вашего сервиса, например tencent/Hunyuan-MT-7B, deepseek-chat, qwen-plus или glm-4-flash"
    ],
    "Error": [
        "错误",
        "エラー",
        "오류",
        "Ошибка"
    ],
    "Exit Compact Overlay": [
        "退出紧凑浮窗",
        "コンパクト表示を終了",
        "간결 오버레이 끄기",
        "Выйти из компактного оверлея"
    ],
    "Exit compact overlay": [
        "退出紧凑浮窗",
        "コンパクト表示を終了",
        "간결 오버레이 끄기",
        "Выйти из компактного оверлея"
    ],
    "Exit failed · Translation stopped": [
        "退出失败 · 翻译已停止",
        "終了失敗 · 翻訳は停止済み",
        "종료 실패 · 번역 중지됨",
        "Ошибка завершения · Перевод остановлен"
    ],
    "Exiting": [
        "正在退出",
        "終了中",
        "종료 중",
        "Завершение"
    ],
    "Exiting…": [
        "正在退出…",
        "終了中…",
        "종료 중…",
        "Завершение…"
    ],
    "Failed": [
        "失败",
        "失敗",
        "실패",
        "Ошибка"
    ],
    "Fast / Game Performance (Recommended)": [
        "Fast / Game Performance (Recommended)",
        "高速 / ゲーム性能（推奨）",
        "빠름 / 게임 성능(권장)",
        "Быстрый / Для игр (рекомендуется)"
    ],
    "Fast uses CPU int8 and a base-level model. Accurate is suited to meetings, slower speech and heavier accents.": [
        "极速模式使用 CPU int8 和 base 级模型。准确模式适合会议、较慢的语速和口音较重的语音。",
        "高速モードでは CPU int8 と base クラスのモデルを使用します。高精度モードは会議やゆっくりした発話、強いアクセントに適しています。",
        "빠름 모드는 CPU int8과 base급 모델을 사용합니다. 정확 모드는 회의나 느린 발화, 억양이 강한 음성에 적합합니다.",
        "В быстром режиме используется CPU int8 и модель уровня base. Точный режим подходит для совещаний, медленной речи и выраженного акцента."
    ],
    "CPU recognition threads": [
        "CPU 识别线程数", "CPU 音声認識スレッド数", "CPU 음성 인식 스레드 수", "Число потоков ЦП для распознавания"
    ],
    "Defaults to 2. Try 1 if your game stutters, or 3 or 4 if captions lag. Applies to CPU recognition.": [
        "默认 2 线程。游戏卡顿时可试 1 线程，字幕延迟较高时可试 3 或 4 线程。仅用于 CPU 识别。",
        "既定は2です。ゲームがカクつく場合は1、字幕が遅れる場合は3か4をお試しください。CPUでの音声認識に適用されます。",
        "기본값은 2입니다. 게임이 끊기면 1을, 자막이 늦으면 3이나 4를 사용해 보세요. CPU 음성 인식에 적용됩니다.",
        "По умолчанию — 2. Если игра подтормаживает, попробуйте 1 поток. Если субтитры запаздывают, попробуйте 3 или 4. Настройка применяется при распознавании на ЦП."
    ],
    "Finish and Start": [
        "完成并启动",
        "完了して開始",
        "완료 및 시작",
        "Завершить и запустить"
    ],
    "Finishing saves your setup and starts loading Whisper. The Lite package may need time to download its first model.": [
        "完成后会保存首次设置状态，并开始加载 Whisper。Lite 包首次加载模型可能需要等待。",
        "完了すると設定を保存し、Whisperの読み込みを開始します。Lite版では最初のモデルのダウンロードに時間がかかる場合があります。",
        "완료하면 설정을 저장하고 Whisper 로딩을 시작합니다. Lite 패키지는 첫 모델 다운로드에 시간이 걸릴 수 있습니다.",
        "Завершение сохраняет настройки и запускает загрузку Whisper. Пакету Lite может потребоваться время для скачивания первой модели."
    ],
    "Font Size": [
        "字号",
        "文字サイズ",
        "글자 크기",
        "Размер шрифта"
    ],
    "Force Quit": [
        "强制退出",
        "強制終了",
        "강제 종료",
        "Завершить принудительно"
    ],
    "Force quit": [
        "强制退出",
        "強制終了",
        "강제 종료",
        "Завершить принудительно"
    ],
    "Force quit this VoxGo process? Unsaved changes may be lost.": [
        "强制退出当前 VoxGo 进程？尚未保存的内容可能丢失。",
        "このVoxGoプロセスを強制終了しますか？未保存の変更が失われる場合があります。",
        "이 VoxGo 프로세스를 강제 종료할까요? 저장하지 않은 변경 사항이 손실될 수 있습니다.",
        "Принудительно завершить этот процесс VoxGo? Несохранённые изменения могут быть потеряны."
    ],
    "Fullscreen Compatibility": [
        "全屏兼容说明",
        "全画面表示の互換性",
        "전체 화면 호환성",
        "Совместимость с полным экраном"
    ],
    "Fullscreen compatibility\nIf the overlay does not appear in exclusive fullscreen games, switch the game to borderless windowed or windowed fullscreen first.\nPlace the overlay on the desktop before locking it to reduce mouse interference.\nIf the game runs as administrator, run VoxGo as administrator as well for more reliable hotkeys and always-on-top behavior.\n\nCurrent hotkeys\n{0}: Show/hide overlay\n{1}: Pause/resume translation\n{2}: Clear subtitles\n{3}: Lock/unlock overlay\n{4}: Toggle compact mode\n\nSystem tray\nThe tray icon can show/hide the overlay, pause/resume, clear subtitles, toggle compact mode, open settings, and quit.\nIf a game covers the overlay or the overlay is hidden, use the tray icon or hotkeys.": [
        "Fullscreen compatibility\nIf the overlay does not appear in exclusive fullscreen games, switch the game to borderless windowed or windowed fullscreen first.\nPlace the overlay on the desktop before locking it to reduce mouse interference.\nIf the game runs as administrator, run VoxGo as administrator as well for more reliable hotkeys and always-on-top behavior.\n\nCurrent hotkeys\n{0}: Show/hide overlay\n{1}: Pause/resume translation\n{2}: Clear subtitles\n{3}: Lock/unlock overlay\n{4}: Toggle compact mode\n\nSystem tray\nThe tray icon can show/hide the overlay, pause/resume, clear subtitles, toggle compact mode, open settings, and quit.\nIf a game covers the overlay or the overlay is hidden, use the tray icon or hotkeys.",
        "全画面表示の互換性\n排他的全画面のゲームで浮動ウィンドウが見えない場合は、まずボーダーレスまたはウィンドウ全画面に切り替えてください。\nデスクトップで位置を調整してからロックすると、マウス操作への干渉を減らせます。\nゲームを管理者として実行している場合はVoxGoも管理者として起動すると、ホットキーと最前面表示が安定します。\n\n現在のホットキー\n{0}: 浮動ウィンドウの表示/非表示\n{1}: 翻訳の一時停止/再開\n{2}: 字幕をクリア\n{3}: 浮動ウィンドウのロック/解除\n{4}: コンパクトモード切替\n\nシステムトレイ\nトレイから浮動ウィンドウの表示、翻訳の一時停止、字幕クリア、コンパクト表示、設定、終了を操作できます。\nゲームに隠れた場合は、トレイまたはホットキーを使用してください。",
        "전체 화면 호환성\n독점 전체 화면 게임에서 오버레이가 보이지 않으면 먼저 테두리 없는 창 또는 창 전체 화면으로 전환하세요.\n바탕 화면에서 위치를 정한 후 잠그면 마우스 간섭을 줄일 수 있습니다.\n게임을 관리자 권한으로 실행한다면 VoxGo도 관리자 권한으로 실행해야 단축키와 맨 위 표시가 더 안정적입니다.\n\n현재 단축키\n{0}: 오버레이 표시/숨기기\n{1}: 번역 일시 중지/재개\n{2}: 자막 지우기\n{3}: 오버레이 잠금/해제\n{4}: 간결 모드 전환\n\n시스템 트레이\n트레이에서 오버레이 표시, 번역 일시 중지, 자막 지우기, 간결 모드, 설정 및 종료를 제어할 수 있습니다.\n게임이 오버레이를 가리거나 숨겨졌으면 트레이 또는 단축키를 사용하세요.",
        "Полноэкранный режим\nЕсли оверлей не виден в эксклюзивном полном экране, сначала включите в игре окно без рамки или оконный полный экран.\nРазместите оверлей на рабочем столе, затем заблокируйте его, чтобы уменьшить помехи мыши.\nЕсли игра запущена от администратора, так же запустите VoxGo для стабильных горячих клавиш и отображения поверх окон.\n\nТекущие горячие клавиши\n{0}: Показать/скрыть оверлей\n{1}: Приостановить/возобновить перевод\n{2}: Очистить субтитры\n{3}: Заблокировать/разблокировать оверлей\n{4}: Переключить компактный режим\n\nСистемный трей\nЗначок трея позволяет управлять оверлеем, переводом, очисткой субтитров, компактным режимом, настройками и выходом.\nЕсли игра закрывает оверлей или он скрыт, используйте трей или горячие клавиши."
    ],
    "GPU Mode Unavailable": [
        "GPU 模式不可用",
        "GPUモードを利用できません",
        "GPU 모드를 사용할 수 없음",
        "Режим GPU недоступен"
    ],
    "GPU mode cannot be enabled yet. VoxGo will fall back to CPU on startup.\nReason: {0}": [
        "GPU 模式暂时无法启用，启动时会降级到 CPU。\n原因: {0}",
        "GPUモードをまだ有効にできません。起動時はCPUを使用します。\n理由: {0}",
        "GPU 모드를 아직 활성화할 수 없습니다. 시작 시 CPU로 전환됩니다.\n이유: {0}",
        "Режим GPU пока недоступен. При запуске VoxGo переключится на CPU.\nПричина: {0}"
    ],
    "Generate Feedback Template": [
        "生成反馈模板",
        "フィードバックテンプレートを生成",
        "피드백 양식 생성",
        "Создать шаблон отзыва"
    ],
    "Google Cloud Translation Basic v2 does not need a model name": [
        "Google Cloud Translation Basic v2 不需要模型名",
        "Google Cloud Translation Basic v2にはモデル名は不要です",
        "Google Cloud Translation Basic v2는 모델 이름이 필요하지 않습니다",
        "Для Google Cloud Translation Basic v2 имя модели не требуется"
    ],
    "Google Cloud Translation Basic v2 uses the official endpoint; no compatible endpoint is needed": [
        "Google Cloud Translation Basic v2 使用固定官方接口，不需要填写兼容地址",
        "Google Cloud Translation Basic v2は公式APIを使用するため、互換APIアドレスは不要です",
        "Google Cloud Translation Basic v2는 공식 API를 사용하므로 호환 주소가 필요하지 않습니다",
        "Google Cloud Translation Basic v2 использует официальный API; совместимый адрес вводить не нужно"
    ],
    "Got It": [
        "知道了",
        "わかりました",
        "알겠습니다",
        "Понятно"
    ],
    "Guide": [
        "说明",
        "ガイド",
        "안내",
        "Руководство"
    ],
    "HF-Mirror.net China": [
        "HF-Mirror.net 国内源",
        "HF-Mirror.net（中国）",
        "HF-Mirror.net 중국",
        "HF-Mirror.net Китай"
    ],
    "Happy to help": [
        "愿意帮助",
        "協力する",
        "도움 제공",
        "Помочь"
    ],
    "Help & Feedback": [
        "帮助与反馈",
        "ヘルプとフィードバック",
        "도움말 및 피드백",
        "Помощь и отзывы"
    ],
    "Help improve VoxGo": [
        "愿意帮助 VoxGo 改进体验",
        "VoxGoの改善に協力する",
        "VoxGo 개선 돕기",
        "Помочь улучшить VoxGo"
    ],
    "Hide Overlay": [
        "隐藏浮窗",
        "浮動ウィンドウを隠す",
        "오버레이 숨기기",
        "Скрыть оверлей"
    ],
    "Hotkey": [
        "快捷键",
        "ホットキー",
        "단축키",
        "Горячая клавиша"
    ],
    "Hotkeys": [
        "快捷键",
        "ホットキー",
        "단축키",
        "Горячие клавиши"
    ],
    "How long to wait before ending buffered speech when no new blocks arrive": [
        "有语音缓冲但没有新音频块时，等待多久主动切段",
        "音声バッファがあり新しいブロックが届かない場合に、区間を終了するまで待つ時間",
        "음성 버퍼가 있지만 새 블록이 들어오지 않을 때 구간을 끝내기 전 대기 시간",
        "Ожидание до завершения накопленной речи, если новые блоки не поступают"
    ],
    "Idle Cut": [
        "空闲切段",
        "無入力時の区間終了",
        "유휴 시 구간 종료",
        "Завершение при простое"
    ],
    "If model download or loading fails, adjust the download source or recognition device and retry. Reset a damaged model cache to download again. Recovery is available after loading fails; models loading or in use cannot be reset.": [
        "模型下载或加载失败时，可先调整下载源或识别设备，再重试。若缓存损坏，可重置模型并重新下载。此操作用于加载失败后的恢复；加载中或正在使用的模型不会被重置。",
        "モデルのダウンロードや読み込みに失敗した場合は、ダウンロード元や認識デバイスを変更して再試行してください。破損したキャッシュはリセットして再ダウンロードできます。復旧操作は読み込み失敗後に利用できます。読み込み中や使用中のモデルはリセットできません。",
        "모델 다운로드나 로딩에 실패하면 다운로드 소스 또는 인식 장치를 바꾸고 다시 시도하세요. 손상된 캐시는 초기화하여 다시 다운로드할 수 있습니다. 복구는 로딩 실패 후 사용할 수 있으며, 로딩 중이거나 사용 중인 모델은 초기화할 수 없습니다.",
        "При ошибке загрузки модели смените источник или устройство распознавания и повторите попытку. Повреждённый кэш можно сбросить для повторного скачивания. Восстановление доступно после ошибки; загружаемую или используемую модель сбросить нельзя."
    ],
    "If the overlay does not appear in exclusive fullscreen games, switch the game to borderless windowed or windowed fullscreen first.\n\nPlace the overlay on the desktop before locking it. Locked mode reduces mouse interference.\n\nHotkeys available in-game: {0} show/hide, {1} pause/resume, {2} clear subtitles.\n\nIf the game runs as administrator, run VoxGo as administrator as well for more reliable hotkeys and always-on-top behavior.": [
        "If the overlay does not appear in exclusive fullscreen games, switch the game to borderless windowed or windowed fullscreen first.\n\nPlace the overlay on the desktop before locking it. Locked mode reduces mouse interference.\n\nHotkeys available in-game: {0} show/hide, {1} pause/resume, {2} clear subtitles.\n\nIf the game runs as administrator, run VoxGo as administrator as well for more reliable hotkeys and always-on-top behavior.",
        "排他的全画面で浮動ウィンドウが見えない場合は、まずゲームをボーダーレスまたはウィンドウ全画面に切り替えてください。\n\nデスクトップで位置を調整してからロックしてください。ロックするとマウス操作への干渉を減らせます。\n\nゲーム中のホットキー: {0} 表示/非表示、{1} 一時停止/再開、{2} 字幕クリア。\n\nゲームが管理者権限で動作している場合は、VoxGoも管理者として起動するとホットキーと最前面表示が安定します。",
        "독점 전체 화면에서 오버레이가 보이지 않으면 먼저 게임을 테두리 없는 창 또는 창 전체 화면으로 바꾸세요.\n\n바탕 화면에서 위치를 정한 다음 잠그세요. 잠금 모드는 마우스 간섭을 줄입니다.\n\n게임 내 단축키: {0} 표시/숨기기, {1} 일시 중지/재개, {2} 자막 지우기.\n\n게임을 관리자 권한으로 실행하면 VoxGo도 관리자 권한으로 실행해야 단축키와 맨 위 표시가 안정적입니다.",
        "Если оверлей не виден в эксклюзивном полном экране, включите окно без рамки или оконный полный экран.\n\nРазместите оверлей на рабочем столе, затем заблокируйте его, чтобы уменьшить помехи мыши.\n\nГорячие клавиши в игре: {0} показать/скрыть, {1} пауза/продолжить, {2} очистить субтитры.\n\nЕсли игра запущена от администратора, запустите VoxGo так же для стабильных горячих клавиш и отображения поверх окон."
    ],
    "Ignore": [
        "忽略",
        "無視",
        "무시",
        "Пропустить"
    ],
    "Ignore This Version": [
        "忽略此版本",
        "このバージョンを無視",
        "이 버전 건너뛰기",
        "Пропустить эту версию"
    ],
    "Ignored v{0}": [
        "已忽略 v{0}",
        "v{0}を無視しました",
        "v{0} 건너뜀",
        "Версия v{0} пропущена"
    ],
    "Input": [
        "输入设备",
        "入力",
        "입력",
        "Вход"
    ],
    "Input device": [
        "输入设备",
        "入力デバイス",
        "입력 장치",
        "Устройство ввода"
    ],
    "Install and Restart": [
        "安装并重启",
        "インストールして再起動",
        "설치 및 다시 시작",
        "Установить и перезапустить"
    ],
    "Interface Language": [
        "界面语言",
        "インターフェース言語",
        "인터페이스 언어",
        "Язык интерфейса"
    ],
    "Interface Language Updated": [
        "界面语言已更新",
        "インターフェース言語を更新しました",
        "인터페이스 언어 변경됨",
        "Язык интерфейса изменён"
    ],
    "Japanese": [
        "日语",
        "日本語",
        "일본어",
        "Японский"
    ],
    "Korean": [
        "韩语",
        "韓国語",
        "한국어",
        "Корейский"
    ],
    "Language Direction Updated": [
        "语言方向已更新",
        "翻訳方向を更新しました",
        "언어 방향 변경됨",
        "Направление перевода изменено"
    ],
    "Later": [
        "稍后提醒",
        "後で",
        "나중에",
        "Позже"
    ],
    "Links": [
        "链接",
        "リンク",
        "링크",
        "Ссылки"
    ],
    "Listening. Play game, video, or Discord audio and watch the meter.": [
        "正在监听声音，播放游戏/视频/Discord 后观察音量条。",
        "音声を確認中です。ゲーム、動画、Discordの音声を再生し、メーターをご覧ください。",
        "소리를 확인 중입니다. 게임, 동영상 또는 Discord 소리를 재생하고 미터를 확인하세요.",
        "Прослушивание. Включите звук игры, видео или Discord и следите за индикатором."
    ],
    "Loading Whisper in the background. First startup may take a while.": [
        "正在后台加载 Whisper 模型，首次运行可能需要等待",
        "Whisperをバックグラウンドで読み込んでいます。初回起動は時間がかかる場合があります。",
        "Whisper를 백그라운드에서 로딩 중입니다. 처음 시작할 때는 시간이 걸릴 수 있습니다.",
        "Whisper загружается в фоне. Первый запуск может занять некоторое время."
    ],
    "Loading speech recognition and translation services in the background": [
        "正在后台加载语音识别和翻译服务",
        "音声認識と翻訳サービスをバックグラウンドで読み込み中",
        "음성 인식 및 번역 서비스를 백그라운드에서 로딩 중",
        "Фоновая загрузка служб распознавания и перевода"
    ],
    "Local": [
        "本地",
        "ローカル",
        "로컬",
        "Локально"
    ],
    "Local model ready": [
        "本地模型已就绪",
        "ローカルモデル準備完了",
        "로컬 모델 준비됨",
        "Локальная модель готова"
    ],
    "Lock / Unlock": [
        "锁定/解锁",
        "ロック / 解除",
        "잠금 / 해제",
        "Блокировка / Разблокировка"
    ],
    "Lock overlay": [
        "锁定浮窗",
        "浮動ウィンドウをロック",
        "오버레이 잠금",
        "Заблокировать оверлей"
    ],
    "Max Capture": [
        "最长捕获",
        "最大取得時間",
        "최대 캡처 길이",
        "Максимальная длительность захвата"
    ],
    "Minimize to tray": [
        "最小化到托盘",
        "トレイに最小化",
        "트레이로 최소화",
        "Свернуть в трей"
    ],
    "Minimizing keeps the current translation state. Scan the overlay QR code to view results on your phone. Quitting stops translation first. Change this choice in Settings.": [
        "最小化后翻译保持当前状态，可在浮窗扫码用手机查看结果。退出会先停止翻译。可在设置中修改关闭行为。",
        "最小化すると現在の翻訳状態を維持します。浮動ウィンドウのQRコードからスマートフォンで結果を確認できます。終了時は先に翻訳を停止します。この設定は「設定」で変更できます。",
        "최소화하면 현재 번역 상태를 유지합니다. 오버레이 QR 코드를 스캔하여 휴대폰에서 결과를 볼 수 있습니다. 종료 시 번역을 먼저 중지합니다. 이 선택은 설정에서 바꿀 수 있습니다.",
        "Сворачивание сохраняет текущее состояние перевода. Сканируйте QR-код оверлея для просмотра на телефоне. Выход сначала останавливает перевод. Этот выбор можно изменить в настройках."
    ],
    "Minimum Speech": [
        "最短语音",
        "最小発話時間",
        "최소 발화 길이",
        "Минимальная длительность речи"
    ],
    "Minimum peak level above the speech threshold in dB; set 0 to disable": [
        "片段峰值至少要高过当前语音门限的 dB；设为 0 可关闭",
        "音声しきい値を超える必要があるピーク値（dB）。0で無効",
        "음성 임계값보다 높아야 하는 최소 피크 레벨(dB)입니다. 0이면 비활성화됩니다",
        "Минимальное превышение порога речи пиковым уровнем в дБ; 0 отключает проверку"
    ],
    "Mobile QR Code": [
        "手机二维码",
        "スマートフォン用QRコード",
        "모바일 QR 코드",
        "QR-код для телефона"
    ],
    "Model": [
        "模型名",
        "モデル",
        "모델",
        "Модель"
    ],
    "Model Download Source": [
        "模型下载源",
        "モデルのダウンロード元",
        "모델 다운로드 소스",
        "Источник загрузки моделей"
    ],
    "Model Download Source Updated": [
        "模型下载源已更新",
        "モデルのダウンロード元を更新しました",
        "모델 다운로드 소스 변경됨",
        "Источник загрузки моделей изменён"
    ],
    "Model cache ready": [
        "模型缓存已就绪",
        "モデルキャッシュ準備完了",
        "모델 캐시 준비됨",
        "Кэш модели готов"
    ],
    "Model download": [
        "模型下载",
        "モデルのダウンロード",
        "모델 다운로드",
        "Загрузка модели"
    ],
    "Model download failed": [
        "模型下载失败",
        "モデルのダウンロードに失敗しました",
        "모델 다운로드 실패",
        "Ошибка загрузки модели"
    ],
    "Model download or loading failed. VoxGo will stay open.\nOpen Settings → Speech Recognition, check network, download source and free disk space, then retry loading. Reset the model cache and download again if needed, or choose a smaller model / CPU. Other settings and translation models are preserved.\n\n": [
        "模型下载或加载失败，程序将保持运行。\n请打开设置 → 语音识别，检查网络、下载源和可用磁盘空间，选择重试加载。\n若仍失败，可选择重置模型缓存并重新下载，或换用较小模型 / CPU。\n其他设置和已下载的翻译模型不会被重置。\n\n",
        "モデルのダウンロードまたは読み込みに失敗しました。VoxGoは開いたままになります。\n設定 → 音声認識でネットワーク、ダウンロード元、ディスク空き容量を確認し、再読み込みしてください。必要ならキャッシュをリセットして再ダウンロードするか、小さいモデル / CPUを選択してください。その他の設定と翻訳モデルは保持されます。\n\n",
        "모델 다운로드 또는 로딩에 실패했습니다. VoxGo는 종료되지 않습니다.\n설정 → 음성 인식에서 네트워크, 다운로드 소스 및 디스크 공간을 확인한 후 다시 로딩하세요. 필요하면 캐시를 초기화하여 다시 다운로드하거나 더 작은 모델 / CPU를 선택하세요. 다른 설정과 번역 모델은 유지됩니다.\n\n",
        "Не удалось скачать или загрузить модель. VoxGo останется открытым.\nОткройте Настройки → Распознавание речи, проверьте сеть, источник и свободное место, затем повторите загрузку. При необходимости сбросьте кэш или выберите меньшую модель / CPU. Другие настройки и модели перевода сохраняются.\n\n"
    ],
    "Model loading or downloading is in progress. Please wait.": [
        "模型正在加载或下载，请等待当前任务完成。",
        "モデルを読み込みまたはダウンロード中です。しばらくお待ちください。",
        "모델 로딩 또는 다운로드 중입니다. 기다려 주세요.",
        "Модель загружается или скачивается. Подождите."
    ],
    "Model ready. Translate offline without an API key.": [
        "模型已就绪，可断网翻译，无需 API Key。",
        "モデルの準備ができました。APIキーなしでオフライン翻訳できます。",
        "모델이 준비되었습니다. API 키 없이 오프라인으로 번역할 수 있습니다.",
        "Модель готова. Можно переводить офлайн без ключа API."
    ],
    "Model recovery": [
        "模型恢复",
        "モデルの復旧",
        "모델 복구",
        "Восстановление модели"
    ],
    "Model: {0}": [
        "模型: {0}",
        "モデル: {0}",
        "모델: {0}",
        "Модель: {0}"
    ],
    "ModelScope China (Recommended)": [
        "ModelScope 国内源（推荐）",
        "ModelScope（中国向け・推奨）",
        "ModelScope 중국(권장)",
        "ModelScope Китай (рекомендуется)"
    ],
    "ModelScope mirror": [
        "ModelScope 国内源",
        "ModelScopeミラー",
        "ModelScope 미러",
        "Зеркало ModelScope"
    ],
    "ModelScope mirror (Recommended in China)": [
        "ModelScope mirror (Recommended in China)",
        "ModelScopeミラー（中国では推奨）",
        "ModelScope 미러(중국에서 권장)",
        "Зеркало ModelScope (рекомендуется в Китае)"
    ],
    "NVIDIA GPU / CUDA": [
        "NVIDIA GPU / CUDA",
        "NVIDIA GPU / CUDA",
        "NVIDIA GPU / CUDA",
        "NVIDIA GPU / CUDA"
    ],
    "NVIDIA GPU detected: {0}\nThis package does not include CUDA DLLs. VoxGo will download the CUDA runtime from the release page.": [
        "已检测到 NVIDIA 显卡: {0}\n当前包未内置 CUDA DLL，VoxGo 将从发布页下载 CUDA 运行库。",
        "NVIDIA GPUを検出しました: {0}\nこのパッケージにはCUDA DLLが含まれていません。リリースページからCUDAランタイムをダウンロードします。",
        "NVIDIA GPU 감지됨: {0}\n이 패키지에는 CUDA DLL이 없습니다. 릴리스 페이지에서 CUDA 런타임을 다운로드합니다.",
        "Обнаружена NVIDIA GPU: {0}\nЭтот пакет не содержит DLL CUDA. VoxGo загрузит среду CUDA со страницы релиза."
    ],
    "New version available: {0}": [
        "发现新版本：{0}",
        "新しいバージョンがあります: {0}",
        "새 버전 사용 가능: {0}",
        "Доступна новая версия: {0}"
    ],
    "New version available: {0}\n\nCurrent version: v{1}\nWhat's new:\n{2}\n\nOpen the download page?": [
        "New version available: {0}\n\nCurrent version: v{1}\nWhat's new:\n{2}\n\nOpen the download page?",
        "新しいバージョンがあります: {0}\n\n現在のバージョン: v{1}\n更新内容:\n{2}\n\nダウンロードページを開きますか？",
        "새 버전 사용 가능: {0}\n\n현재 버전: v{1}\n변경 내용:\n{2}\n\n다운로드 페이지를 열까요?",
        "Доступна новая версия: {0}\n\nТекущая версия: v{1}\nЧто нового:\n{2}\n\nОткрыть страницу загрузки?"
    ],
    "Next": [
        "下一步",
        "次へ",
        "다음",
        "Далее"
    ],
    "No": [
        "否",
        "いいえ",
        "아니요",
        "Нет"
    ],
    "No clear sound yet": [
        "暂未检测到明显声音",
        "明確な音声はまだ検出されていません",
        "뚜렷한 소리가 아직 감지되지 않음",
        "Явный звук пока не обнаружен"
    ],
    "No display adapter name detected": [
        "未检测到显卡名称",
        "ディスプレイアダプター名を検出できませんでした",
        "디스플레이 어댑터 이름을 감지하지 못함",
        "Название видеокарты не обнаружено"
    ],
    "No update on the current channel": [
        "当前通道没有新版本",
        "現在のチャンネルに更新はありません",
        "현재 채널에 업데이트 없음",
        "В текущем канале обновлений нет"
    ],
    "No usable audio device was found. Check its connection or select one in Settings.": [
        "未找到可用音频设备，请检查连接或在设置中选择设备。",
        "利用可能な音声デバイスが見つかりません。接続を確認するか、「設定」で選択してください。",
        "사용 가능한 오디오 장치를 찾지 못했습니다. 연결을 확인하거나 설정에서 선택하세요.",
        "Рабочее аудиоустройство не найдено. Проверьте подключение или выберите его в настройках."
    ],
    "Not set": [
        "未设置",
        "未設定",
        "설정 안 됨",
        "Не задано"
    ],
    "Number of consecutive silent blocks needed to end a segment": [
        "连续多少个静音块后切出一段",
        "区間を終了するまでに必要な連続無音ブロック数",
        "구간을 끝내는 데 필요한 연속 무음 블록 수",
        "Число последовательных тихих блоков для завершения фрагмента"
    ],
    "Number of consecutive voiced blocks needed to detect speech": [
        "连续多少个有声块后判定开始说话",
        "発話を検出するまでに必要な連続音声ブロック数",
        "발화 감지에 필요한 연속 음성 블록 수",
        "Число последовательных речевых блоков для начала речи"
    ],
    "OK": [
        "确定",
        "OK",
        "확인",
        "ОК"
    ],
    "OPUS-MT English ↔ Chinese (CPU)": [
        "OPUS-MT English ↔ 中文 (CPU)",
        "OPUS-MT 英語 ↔ 中国語（CPU）",
        "OPUS-MT 영어 ↔ 중국어(CPU)",
        "OPUS-MT Английский ↔ Китайский (CPU)"
    ],
    "Off": [
        "关闭",
        "オフ",
        "끄기",
        "Выкл."
    ],
    "Off by default: the multilingual model detects the input language, so Chinese audio can be skipped.\nEnable only when the audio is almost entirely English.": [
        "默认关闭：使用多语言模型检测输入语言，中文声音会被跳过。\n只有音频几乎全是英文时才建议开启。",
        "既定ではオフです。多言語モデルが入力言語を検出するため、中国語音声をスキップできます。\n音声がほぼ英語のみの場合にだけ有効にしてください。",
        "기본값은 꺼짐입니다. 다국어 모델이 입력 언어를 감지하므로 중국어 음성을 건너뛸 수 있습니다.\n오디오가 거의 전부 영어일 때만 켜세요.",
        "По умолчанию отключено: многоязычная модель определяет язык и может пропускать китайскую речь.\nВключайте, только если почти вся речь английская."
    ],
    "Official Hugging Face": [
        "官方 Hugging Face",
        "公式Hugging Face",
        "공식 Hugging Face",
        "Официальный Hugging Face"
    ],
    "Offline Translation": [
        "本地离线翻译 / Offline Translation",
        "オフライン翻訳",
        "오프라인 번역",
        "Офлайн-перевод"
    ],
    "Offline mode: no network or API key; first download is about 317 MB, uses more memory, and may be weaker than online APIs on gaming slang and complex sentences.": [
        "本地离线模式：无需网络或 API Key；首次下载约 317 MB，占用更多内存，游戏术语和复杂句质量可能弱于在线 API。",
        "オフラインモードではネットワークやAPIキーは不要です。初回ダウンロードは約317 MBで、より多くのメモリを使用します。ゲーム用語や複雑な文の品質はオンラインAPIより劣る場合があります。",
        "오프라인 모드는 네트워크나 API 키가 필요 없습니다. 최초 다운로드는 약 317 MB이며 메모리를 더 사용합니다. 게임 은어나 복잡한 문장은 온라인 API보다 품질이 낮을 수 있습니다.",
        "Офлайн-режим не требует сети или ключа API. Первая загрузка — около 317 МБ, расход памяти выше; игровой сленг и сложные фразы могут переводиться хуже онлайн-API."
    ],
    "Offline supports English ↔ Chinese only. Other supported directions require an online provider and your API key. No automatic switch.": [
        "离线翻译仅支持英语 ↔ 中文。其他支持的语言方向需自行选择在线服务并配置 API Key；不会自动切换。",
        "オフラインは英語 ↔ 中国語のみ対応します。他の対応方向にはオンラインサービスとご自身のAPIキーが必要です。自動切替は行いません。",
        "오프라인은 영어 ↔ 중국어만 지원합니다. 다른 지원 방향은 온라인 서비스와 본인의 API 키가 필요하며 자동으로 전환하지 않습니다.",
        "Офлайн доступен только между английским и китайским. Для других направлений выберите онлайн-сервис и свой ключ API. Автоматического переключения нет."
    ],
    "Offline translation is supported; select it to download the model.": [
        "支持本地离线翻译；选择后可下载模型。",
        "オフライン翻訳に対応しています。選択するとモデルをダウンロードできます。",
        "오프라인 번역을 지원합니다. 선택하면 모델을 다운로드할 수 있습니다.",
        "Офлайн-перевод поддерживается; выберите его, чтобы скачать модель."
    ],
    "On": [
        "开启",
        "オン",
        "켜기",
        "Вкл."
    ],
    "One-time download: about 317 MB. Then translate English ↔ Chinese offline without an API key.": [
        "首次需联网下载约 317 MB。准备完成后，中英双向翻译无需联网或 API Key。",
        "初回のみ約317 MBのダウンロードが必要です。その後はAPIキーなしで英語 ↔ 中国語をオフライン翻訳できます。",
        "최초 1회 약 317 MB를 다운로드합니다. 이후 API 키 없이 영어 ↔ 중국어를 오프라인으로 번역할 수 있습니다.",
        "Однократная загрузка около 317 МБ. Затем можно переводить между английским и китайским офлайн без ключа API."
    ],
    "Only the selected official Whisper model cache will be deleted and downloaded again. API configuration, other settings, and custom models will not be deleted.\n\nDownloading requires an internet connection and may take a while. Continue?": [
        "将仅删除当前选用的 Whisper 官方模型缓存，并重新下载模型。不会删除 API 配置、其他设置或自定义模型。\n\n下载需要网络连接，可能耗时较长。是否继续？",
        "選択した公式Whisperモデルのキャッシュのみを削除して再ダウンロードします。API設定、その他の設定、カスタムモデルは削除しません。\n\nダウンロードにはネット接続が必要で、時間がかかる場合があります。続行しますか？",
        "선택한 공식 Whisper 모델 캐시만 삭제하고 다시 다운로드합니다. API 설정, 다른 설정 및 사용자 지정 모델은 삭제하지 않습니다.\n\n다운로드에는 인터넷이 필요하며 시간이 걸릴 수 있습니다. 계속할까요?",
        "Будет удалён и скачан заново только кэш выбранной официальной модели Whisper. Настройки API, другие настройки и пользовательские модели не удаляются.\n\nНужно подключение к интернету; загрузка может занять время. Продолжить?"
    ],
    "Only used for a custom Hugging Face endpoint; ModelScope is not a Hugging Face endpoint": [
        "仅自定义 Hugging Face Endpoint 使用；ModelScope 不是 Hugging Face endpoint",
        "カスタムHugging Faceエンドポイント専用です。ModelScopeはHugging Faceエンドポイントではありません",
        "사용자 지정 Hugging Face 엔드포인트에만 사용합니다. ModelScope는 Hugging Face 엔드포인트가 아닙니다",
        "Используется только для своего адреса Hugging Face; ModelScope не является адресом Hugging Face"
    ],
    "Open": [
        "打开",
        "開く",
        "열기",
        "Открыть"
    ],
    "Open Downloads": [
        "打开下载页",
        "ダウンロードページを開く",
        "다운로드 페이지 열기",
        "Открыть загрузки"
    ],
    "Open Issue": [
        "打开 Issue",
        "Issueを開く",
        "Issue 열기",
        "Открыть Issue"
    ],
    "OpenAI-compatible": [
        "OpenAI 兼容",
        "OpenAI互換",
        "OpenAI 호환",
        "Совместимый с OpenAI"
    ],
    "OpenAI-compatible API Key": [
        "OpenAI 兼容 API Key",
        "OpenAI互換APIキー",
        "OpenAI 호환 API 키",
        "Ключ совместимого API OpenAI"
    ],
    "OpenAI-compatible supports SiliconFlow, DeepSeek, Qwen, GLM and local models; Google uses Cloud Translation Basic v2": [
        "OpenAI 兼容适合硅基流动、DeepSeek、Qwen、GLM 和本地模型；Google 使用 Cloud Translation Basic v2",
        "OpenAI互換はSiliconFlow、DeepSeek、Qwen、GLM、ローカルモデルに対応します。GoogleはCloud Translation Basic v2を使用します",
        "OpenAI 호환은 SiliconFlow, DeepSeek, Qwen, GLM 및 로컬 모델을 지원합니다. Google은 Cloud Translation Basic v2를 사용합니다",
        "Совместимый API OpenAI подходит для SiliconFlow, DeepSeek, Qwen, GLM и локальных моделей; Google использует Cloud Translation Basic v2"
    ],
    "Opening audio device...": [
        "正在打开音频设备...",
        "音声デバイスを開いています...",
        "오디오 장치 여는 중...",
        "Открытие аудиоустройства..."
    ],
    "Original Color": [
        "原文颜色",
        "原文の色",
        "원문 색상",
        "Цвет оригинала"
    ],
    "Overlay Settings": [
        "浮窗设置",
        "浮動ウィンドウの設定",
        "오버레이 설정",
        "Настройки оверлея"
    ],
    "PAUSED": [
        "已暂停",
        "一時停止中",
        "일시 중지됨",
        "ПАУЗА"
    ],
    "Pause / Resume": [
        "暂停/恢复",
        "一時停止 / 再開",
        "일시 중지 / 재개",
        "Пауза / Продолжить"
    ],
    "Pause Translation": [
        "暂停翻译",
        "翻訳を一時停止",
        "번역 일시 중지",
        "Приостановить перевод"
    ],
    "Pause translation": [
        "暂停翻译",
        "翻訳を一時停止",
        "번역 일시 중지",
        "Приостановить перевод"
    ],
    "Paused": [
        "暂停",
        "一時停止中",
        "일시 중지됨",
        "Приостановлено"
    ],
    "Play game, Discord, or video audio; the level meter should move.": [
        "播放游戏、Discord 或视频声音后，音量条应该跳动。",
        "ゲーム、Discord、動画の音声を再生すると、音量メーターが動きます。",
        "게임, Discord 또는 동영상 소리를 재생하면 볼륨 미터가 움직여야 합니다.",
        "Включите звук игры, Discord или видео — индикатор уровня должен двигаться."
    ],
    "Pre-roll": [
        "句首缓冲",
        "プリロール",
        "프리롤",
        "Предзапись"
    ],
    "Preparing GPU Mode": [
        "正在准备 GPU 模式",
        "GPUモードを準備中",
        "GPU 모드 준비 중",
        "Подготовка режима GPU"
    ],
    "Preparing download": [
        "正在准备下载",
        "ダウンロードを準備中",
        "다운로드 준비 중",
        "Подготовка загрузки"
    ],
    "Preparing installation. VoxGo will close and restart…": [
        "正在准备安装，程序即将退出并重启…",
        "インストールを準備中です。VoxGoを終了して再起動します…",
        "설치를 준비 중입니다. VoxGo가 종료되고 다시 시작됩니다…",
        "Подготовка установки. VoxGo закроется и перезапустится…"
    ],
    "Preparing the model in the background. You can keep using the overlay, hotkeys, and online translation; closing this window will not stop the download.": [
        "正在后台准备模型；可以继续使用浮窗、快捷键和在线翻译，关闭此窗口也不会停止下载。",
        "モデルをバックグラウンドで準備しています。浮動ウィンドウ、ホットキー、オンライン翻訳は引き続き利用できます。このウィンドウを閉じてもダウンロードは停止しません。",
        "모델을 백그라운드에서 준비 중입니다. 오버레이, 단축키 및 온라인 번역을 계속 사용할 수 있으며 이 창을 닫아도 다운로드는 중지되지 않습니다.",
        "Модель подготавливается в фоне. Оверлей, горячие клавиши и онлайн-перевод остаются доступны; закрытие этого окна не остановит загрузку."
    ],
    "Press a hotkey...": [
        "请按快捷键...",
        "ショートカットキーを押してください...",
        "단축키를 누르세요...",
        "Нажмите сочетание клавиш..."
    ],
    "Preview and Copy Diagnostics": [
        "预览并复制诊断信息",
        "診断情報を確認してコピー",
        "진단 정보 미리 보기 및 복사",
        "Просмотреть и скопировать диагностику"
    ],
    "Privacy": [
        "隐私",
        "プライバシー",
        "개인정보",
        "Конфиденциальность"
    ],
    "Privacy information": [
        "隐私说明",
        "プライバシーに関する説明",
        "개인정보 안내",
        "Сведения о конфиденциальности"
    ],
    "Processing failed": [
        "处理失败",
        "処理に失敗しました",
        "처리 실패",
        "Ошибка обработки"
    ],
    "Program started": [
        "程序已启动",
        "起動しました",
        "프로그램 시작됨",
        "Программа запущена"
    ],
    "Provider: {0}": [
        "服务商: {0}",
        "翻訳サービス: {0}",
        "번역 서비스: {0}",
        "Сервис: {0}"
    ],
    "Pure English environment, use English-only model for speed": [
        "纯英文环境，使用英文专用模型加速",
        "英語のみの環境で英語専用モデルを使用して高速化",
        "영어 전용 환경에서 영어 모델로 속도 향상",
        "Среда только на английском: ускорить английской моделью"
    ],
    "Quit": [
        "退出",
        "終了",
        "종료",
        "Выход"
    ],
    "Quit VoxGo": [
        "退出程序",
        "VoxGoを終了",
        "VoxGo 종료",
        "Выйти из VoxGo"
    ],
    "Ready to Start Live Translation": [
        "准备启动实时翻译",
        "リアルタイム翻訳を開始する準備ができました",
        "실시간 번역 시작 준비됨",
        "Всё готово к переводу в реальном времени"
    ],
    "Recognition Device": [
        "识别设备",
        "認識デバイス",
        "인식 장치",
        "Устройство распознавания"
    ],
    "Recognition Device Updated": [
        "识别设备已更新",
        "認識デバイスを更新しました",
        "인식 장치 변경됨",
        "Устройство распознавания изменено"
    ],
    "Recognition Language": [
        "识别语言",
        "認識する言語",
        "인식 언어",
        "Язык распознавания"
    ],
    "Recognition Tuning": [
        "识别调校",
        "認識の調整",
        "인식 조정",
        "Настройка распознавания"
    ],
    "Reconnecting to an audio device…": [
        "正在重新连接音频设备…",
        "音声デバイスに再接続中…",
        "오디오 장치에 다시 연결 중…",
        "Повторное подключение аудиоустройства…"
    ],
    "Recovering audio device": [
        "音频设备恢复中",
        "音声デバイスを復旧中",
        "오디오 장치 복구 중",
        "Восстановление аудиоустройства"
    ],
    "Refresh": [
        "刷新",
        "更新",
        "새로 고침",
        "Обновить"
    ],
    "Remember my choice": [
        "以后不再提示",
        "この選択を記憶する",
        "선택 기억하기",
        "Запомнить мой выбор"
    ],
    "Repository: {0}": [
        "仓库: {0}",
        "リポジトリ: {0}",
        "저장소: {0}",
        "Репозиторий: {0}"
    ],
    "Reset": [
        "重置",
        "リセット",
        "초기화",
        "Сбросить"
    ],
    "Reset Model and Download Again": [
        "重置识别模型并重新下载",
        "モデルをリセットして再ダウンロード",
        "모델 초기화 및 다시 다운로드",
        "Сбросить модель и скачать заново"
    ],
    "Reset Overlay Position": [
        "重置浮窗位置",
        "浮動ウィンドウの位置をリセット",
        "오버레이 위치 초기화",
        "Сбросить положение оверлея"
    ],
    "Reset Recognition Model": [
        "重置识别模型",
        "認識モデルをリセット",
        "인식 모델 초기화",
        "Сбросить модель распознавания"
    ],
    "Response Mode": [
        "响应模式",
        "応答モード",
        "응답 모드",
        "Режим отклика"
    ],
    "Restore Defaults": [
        "恢复默认",
        "既定値に戻す",
        "기본값 복원",
        "Восстановить значения по умолчанию"
    ],
    "Resume Translation": [
        "恢复翻译",
        "翻訳を再開",
        "번역 재개",
        "Возобновить перевод"
    ],
    "Resume translation": [
        "恢复翻译",
        "翻訳を再開",
        "번역 재개",
        "Возобновить перевод"
    ],
    "Retry": [
        "重试",
        "再試行",
        "다시 시도",
        "Повторить"
    ],
    "Retry Exit": [
        "再次退出",
        "終了を再試行",
        "종료 다시 시도",
        "Повторить выход"
    ],
    "Retry Model Load": [
        "重试加载识别模型",
        "モデル読み込みを再試行",
        "모델 로딩 다시 시도",
        "Повторить загрузку модели"
    ],
    "Retry quit": [
        "重试退出",
        "終了を再試行",
        "종료 다시 시도",
        "Повторить выход"
    ],
    "Running": [
        "运行中",
        "実行中",
        "실행 중",
        "Работает"
    ],
    "Russian": [
        "俄语",
        "ロシア語",
        "러시아어",
        "Русский"
    ],
    "Save": [
        "保存",
        "保存",
        "저장",
        "Сохранить"
    ],
    "Segments with less voiced audio are discarded before recognition; set 0 to disable": [
        "低于这个语音活跃时长的片段会在识别前丢弃；设为 0 可关闭",
        "音声の有効時間がこの値より短い区間は認識前に破棄します。0で無効にできます",
        "실제 음성이 이 길이보다 짧은 구간은 인식 전에 버립니다. 0이면 비활성화됩니다",
        "Фрагменты с меньшей длительностью речи отбрасываются до распознавания; 0 отключает проверку"
    ],
    "Select Color": [
        "选择颜色",
        "色を選択",
        "색 선택",
        "Выбор цвета"
    ],
    "Sends one test sentence per click. The button briefly cools down after the request.": [
        "会发送一句测试文本；每次点击只调用一次接口，结束后按钮会短暂冷却。",
        "クリックごとにテスト文を1つ送信します。リクエスト後はボタンが短時間無効になります。",
        "클릭할 때마다 테스트 문장 하나를 보냅니다. 요청 후 버튼이 잠시 비활성화됩니다.",
        "При каждом нажатии отправляется одна тестовая фраза. После запроса кнопка ненадолго блокируется."
    ],
    "Sends one test sentence; each click makes one request and then briefly cools down.": [
        "会发送一句测试文本；每次点击只调用一次接口，结束后按钮会短暂冷却。",
        "テスト文を1つ送信します。クリックごとに1回リクエストし、短時間待機します。",
        "테스트 문장 하나를 보냅니다. 클릭마다 요청 1회 후 잠시 대기합니다.",
        "Отправляется одна тестовая фраза: один запрос на нажатие, затем короткая пауза."
    ],
    "Set Up Later and Start": [
        "稍后设置并启动",
        "後で設定して開始",
        "나중에 설정하고 시작",
        "Настроить позже и запустить"
    ],
    "Settings": [
        "设置",
        "設定",
        "설정",
        "Настройки"
    ],
    "Settings Not Saved": [
        "设置尚未保存",
        "設定が保存されていません",
        "설정 저장 안 됨",
        "Настройки не сохранены"
    ],
    "Settings Saved": [
        "设置已保存",
        "設定を保存しました",
        "설정 저장됨",
        "Настройки сохранены"
    ],
    "Settings could not be saved. Please apply Settings again.": [
        "设置未能保存，请稍后重新应用设置。",
        "設定を保存できませんでした。再度適用してください。",
        "설정을 저장하지 못했습니다. 설정을 다시 적용하세요.",
        "Не удалось сохранить настройки. Примените их ещё раз."
    ],
    "Show / Hide": [
        "显示/隐藏",
        "表示 / 非表示",
        "표시 / 숨기기",
        "Показать / Скрыть"
    ],
    "Show Overlay": [
        "显示浮窗",
        "浮動ウィンドウを表示",
        "오버레이 표시",
        "Показать оверлей"
    ],
    "Show and log latency metrics": [
        "显示并记录延迟指标",
        "遅延指標を表示して記録",
        "지연 지표 표시 및 기록",
        "Показывать и записывать задержки"
    ],
    "Show original speech text": [
        "显示语音原文",
        "認識した原文を表示",
        "인식한 원문 표시",
        "Показывать распознанную речь"
    ],
    "Shutdown incomplete": [
        "退出未完成",
        "終了が完了していません",
        "종료가 완료되지 않음",
        "Завершение не закончено"
    ],
    "Shutdown is incomplete. Translation is paused. Please retry quitting from the tray.": [
        "退出未完成，翻译已暂停。请从托盘重试退出。",
        "終了が完了していません。翻訳は一時停止しています。トレイから再度終了してください。",
        "종료가 완료되지 않았습니다. 번역은 일시 중지되었습니다. 트레이에서 다시 종료하세요.",
        "Завершение не закончено. Перевод приостановлен. Повторите выход через трей."
    ],
    "Shutdown timed out. Translation is paused. You can force quit from the tray.": [
        "退出超时，翻译已暂停。可从托盘强制退出。",
        "終了処理がタイムアウトしました。翻訳は一時停止しています。トレイから強制終了できます。",
        "종료 시간이 초과되었습니다. 번역은 일시 중지되었으며 트레이에서 강제 종료할 수 있습니다.",
        "Истекло время завершения. Перевод приостановлен. Можно завершить принудительно через трей."
    ],
    "Silence Blocks": [
        "静音块数",
        "無音ブロック数",
        "무음 블록 수",
        "Тихие блоки"
    ],
    "Sound detected": [
        "检测到声音",
        "音声を検出しました",
        "소리 감지됨",
        "Звук обнаружен"
    ],
    "Source: {0}": [
        "来源: {0}",
        "ダウンロード元: {0}",
        "소스: {0}",
        "Источник: {0}"
    ],
    "Speech": [
        "语音",
        "音声",
        "음성",
        "Речь"
    ],
    "Speech recognition model": [
        "语音识别模型",
        "音声認識モデル",
        "음성 인식 모델",
        "Модель распознавания речи"
    ],
    "Speech service unavailable": [
        "语音服务暂不可用",
        "音声サービスを利用できません",
        "음성 서비스를 사용할 수 없음",
        "Служба распознавания недоступна"
    ],
    "Stable": [
        "Stable",
        "安定版",
        "안정",
        "Стабильный"
    ],
    "Startup failed": [
        "启动失败",
        "起動に失敗しました",
        "시작 실패",
        "Ошибка запуска"
    ],
    "Status": [
        "状态",
        "状態",
        "상태",
        "Статус"
    ],
    "Stop": [
        "停止",
        "停止",
        "중지",
        "Остановить"
    ],
    "Submit Feedback": [
        "提交反馈",
        "フィードバックを送信",
        "피드백 보내기",
        "Отправить отзыв"
    ],
    "Success": [
        "成功",
        "成功",
        "성공",
        "Успешно"
    ],
    "Swap recognition and target languages": [
        "交换识别语言和翻译目标语言",
        "認識言語と翻訳先言語を入れ替える",
        "인식 언어와 번역 대상 언어 바꾸기",
        "Поменять языки распознавания и перевода"
    ],
    "System Tray Unavailable": [
        "系统托盘不可用",
        "システムトレイを利用できません",
        "시스템 트레이를 사용할 수 없음",
        "Системный трей недоступен"
    ],
    "System audio": [
        "系统声音",
        "システム音声",
        "시스템 오디오",
        "Системный звук"
    ],
    "Target Language": [
        "翻译目标语言",
        "翻訳先言語",
        "번역 대상 언어",
        "Язык перевода"
    ],
    "Test API Key": [
        "测试 API Key",
        "APIキーをテスト",
        "API 키 테스트",
        "Проверить ключ API"
    ],
    "Test Audio": [
        "测试音频",
        "音声をテスト",
        "오디오 테스트",
        "Проверить звук"
    ],
    "Test Translation": [
        "测试翻译",
        "翻訳をテスト",
        "번역 테스트",
        "Проверить перевод"
    ],
    "Test failed: {0}": [
        "测试失败：{0}",
        "テストに失敗しました: {0}",
        "테스트 실패: {0}",
        "Ошибка проверки: {0}"
    ],
    "Test succeeded: {0}\nElapsed: {1} ms": [
        "测试成功：{0}\n耗时：{1} ms",
        "テスト成功: {0}\n所要時間: {1} ms",
        "테스트 성공: {0}\n소요 시간: {1} ms",
        "Проверка успешна: {0}\nВремя: {1} мс"
    ],
    "Testing the translation endpoint...": [
        "正在测试翻译接口...",
        "翻訳APIをテストしています...",
        "번역 API 테스트 중...",
        "Проверка API перевода..."
    ],
    "Testing...": [
        "测试中...",
        "テスト中...",
        "테스트 중...",
        "Проверка..."
    ],
    "The Lite package downloads Whisper on first use; ModelScope is recommended in mainland China": [
        "lite 包首次运行会下载 Whisper 模型；大陆网络推荐 ModelScope 国内源",
        "Lite版は初回使用時にWhisperをダウンロードします。中国本土ではModelScopeを推奨します",
        "Lite 패키지는 처음 사용할 때 Whisper를 다운로드합니다. 중국 본토에서는 ModelScope를 권장합니다",
        "Пакет Lite скачивает Whisper при первом использовании; в материковом Китае рекомендуется ModelScope"
    ],
    "The Windows system tray is unavailable. Use {0} to show or hide the overlay.": [
        "Windows 系统托盘不可用。请使用 {0} 显示或隐藏浮窗。",
        "Windowsシステムトレイを利用できません。{0}で浮動ウィンドウを表示または非表示にしてください。",
        "Windows 시스템 트레이를 사용할 수 없습니다. {0}로 오버레이를 표시하거나 숨기세요.",
        "Системный трей Windows недоступен. Используйте {0}, чтобы показать или скрыть оверлей."
    ],
    "The main interface has switched to English.": [
        "主要界面已切换为简体中文",
        "インターフェースを日本語に切り替えました。",
        "인터페이스가 한국어로 변경되었습니다.",
        "Интерфейс переключён на русский язык."
    ],
    "The model is in use. Restart VoxGo; if loading fails, retry or reset the cache in Settings.": [
        "模型正在使用中。请退出后重新启动；若加载失败，可在设置中重试或重置缓存。",
        "モデルを使用中です。VoxGoを再起動してください。読み込みに失敗した場合は「設定」で再試行するかキャッシュをリセットしてください。",
        "모델을 사용 중입니다. VoxGo를 다시 시작하세요. 로딩에 실패하면 설정에서 다시 시도하거나 캐시를 초기화하세요.",
        "Модель используется. Перезапустите VoxGo; при ошибке загрузки повторите попытку или сбросьте кэш в настройках."
    ],
    "The reverse direction is unavailable for this selection": [
        "此方向不支持互换，请选择可用的语言方向",
        "選択した方向は逆向きにできません",
        "선택한 방향은 반대로 전환할 수 없습니다",
        "Обратное направление для этого выбора недоступно"
    ],
    "The statistics choice could not be saved. Please apply Settings again. Other running VoxGo instances and future launches may still use the previous choice.": [
        "统计授权选择未能保存，请稍后重新应用设置。其他运行中的 VoxGo 和重启后的授权状态可能仍为原值。",
        "統計への同意設定を保存できませんでした。再度設定を適用してください。他の実行中のVoxGoや次回起動時には以前の選択が使われる可能性があります。",
        "통계 동의 설정을 저장하지 못했습니다. 설정을 다시 적용하세요. 다른 실행 중인 VoxGo나 다음 실행에서는 이전 선택을 사용할 수 있습니다.",
        "Не удалось сохранить согласие на статистику. Примените настройки повторно. Другие экземпляры VoxGo и следующие запуски могут использовать прежний выбор."
    ],
    "The system tray is unavailable. The overlay will stay visible. Retry later or choose Quit.": [
        "系统托盘不可用，浮窗将保持显示。请稍后重试或选择退出程序。",
        "システムトレイを利用できません。浮動ウィンドウは表示されたままになります。後で再試行するか「終了」を選んでください。",
        "시스템 트레이를 사용할 수 없습니다. 오버레이는 계속 표시됩니다. 나중에 다시 시도하거나 종료를 선택하세요.",
        "Системный трей недоступен. Оверлей останется видимым. Повторите позже или выберите «Выход»."
    ],
    "The translation endpoint returned an empty result": [
        "翻译接口返回空结果",
        "翻訳APIが空の結果を返しました",
        "번역 API가 빈 결과를 반환했습니다",
        "API перевода вернул пустой результат"
    ],
    "These segmentation parameters are controlled by the response-mode preset.\nSwitch Response Mode to Custom on the Speech tab before editing them.": [
        "切段参数由响应模式预设控制。\n要修改请到“语音”页改为“自定义”。",
        "これらの区間分割パラメーターは応答モードのプリセットで管理されます。\n編集するには「音声」タブで応答モードを「カスタム」にしてください。",
        "이 구간 분할 매개변수는 응답 모드 프리셋이 제어합니다.\n수정하려면 음성 탭에서 응답 모드를 사용자 지정으로 바꾸세요.",
        "Эти параметры сегментации заданы пресетом отклика.\nДля редактирования выберите пользовательский режим на вкладке «Речь»."
    ],
    "This choice applies to the setup wizard immediately and becomes the VoxGo interface language.": [
        "此选择会立即应用到首次启动向导，并保存为 VoxGo 的界面语言。",
        "この選択は初回設定にすぐ反映され、VoxGoのインターフェース言語として保存されます。",
        "이 선택은 초기 설정에 즉시 적용되며 VoxGo 인터페이스 언어로 저장됩니다.",
        "Выбор сразу применяется к мастеру настройки и сохраняется как язык интерфейса VoxGo."
    ],
    "Translation": [
        "翻译",
        "翻訳",
        "번역",
        "Перевод"
    ],
    "Translation Color": [
        "译文颜色",
        "翻訳文の色",
        "번역문 색상",
        "Цвет перевода"
    ],
    "Translation Provider": [
        "翻译服务",
        "翻訳サービス",
        "번역 서비스",
        "Сервис перевода"
    ],
    "Translation Provider Updated": [
        "翻译接口已更新",
        "翻訳サービスを更新しました",
        "번역 서비스 변경됨",
        "Сервис перевода изменён"
    ],
    "Translation Status": [
        "翻译状态",
        "翻訳の状態",
        "번역 상태",
        "Состояние перевода"
    ],
    "Translation history": [
        "翻译历史",
        "翻訳履歴",
        "번역 기록",
        "История перевода"
    ],
    "Translation is paused, but some background resources have not stopped. Retry later or force quit this VoxGo process.": [
        "翻译已暂停，尚有后台资源未释放。可以稍后重试，或强制退出当前 VoxGo。",
        "翻訳は一時停止していますが、一部のバックグラウンド処理が終了していません。後で再試行するか、このVoxGoプロセスを強制終了してください。",
        "번역은 일시 중지되었지만 일부 백그라운드 작업이 멈추지 않았습니다. 나중에 다시 시도하거나 이 VoxGo 프로세스를 강제 종료하세요.",
        "Перевод приостановлен, но часть фоновых ресурсов ещё работает. Повторите позже или принудительно завершите этот процесс VoxGo."
    ],
    "Translation paused": [
        "翻译已暂停",
        "翻訳を一時停止しました",
        "번역 일시 중지됨",
        "Перевод приостановлен"
    ],
    "Translation provider: {0}\nAudio device: {1}\nDebug mode: {2}": [
        "翻译服务：{0}\n音频设备：{1}\n调试模式：{2}",
        "翻訳サービス: {0}\n音声デバイス: {1}\nデバッグモード: {2}",
        "번역 서비스: {0}\n오디오 장치: {1}\n디버그 모드: {2}",
        "Сервис перевода: {0}\nАудиоустройство: {1}\nРежим отладки: {2}"
    ],
    "Translation resumed": [
        "翻译已恢复",
        "翻訳を再開しました",
        "번역 재개됨",
        "Перевод возобновлён"
    ],
    "Trigger Blocks": [
        "触发块数",
        "発話開始ブロック数",
        "발화 감지 블록 수",
        "Блоки начала речи"
    ],
    "Trigger Margin": [
        "触发余量",
        "検出マージン",
        "감지 여유값",
        "Запас порога"
    ],
    "Triggered: {0}": [
        "已触发: {0}",
        "実行しました: {0}",
        "실행됨: {0}",
        "Сработало: {0}"
    ],
    "Unlock overlay": [
        "解锁浮窗",
        "浮動ウィンドウのロック解除",
        "오버레이 잠금 해제",
        "Разблокировать оверлей"
    ],
    "Unsupported direction: select an available source and target language.": [
        "不支持此语言方向，请选择可用的源语言和目标语言。",
        "この翻訳方向には対応していません。利用可能な入力言語と翻訳先を選択してください。",
        "지원하지 않는 언어 방향입니다. 사용 가능한 원본 및 대상 언어를 선택하세요.",
        "Направление не поддерживается: выберите доступные исходный и целевой языки."
    ],
    "Update Available": [
        "发现新版本",
        "更新があります",
        "업데이트 사용 가능",
        "Доступно обновление"
    ],
    "Update Check Settings Updated": [
        "更新检查已更新",
        "更新確認の設定を変更しました",
        "업데이트 확인 설정 변경됨",
        "Настройки проверки обновлений изменены"
    ],
    "Update available; click to open Settings": [
        "有可用更新，点击打开设置",
        "更新があります。クリックして設定を開く",
        "업데이트가 있습니다. 클릭하여 설정 열기",
        "Есть обновление; нажмите, чтобы открыть настройки"
    ],
    "Update verified. Click below to install.": [
        "更新已校验，点击下方按钮安装。",
        "更新の検証が完了しました。下のボタンからインストールできます。",
        "업데이트 검증이 완료되었습니다. 아래를 눌러 설치하세요.",
        "Обновление проверено. Нажмите ниже для установки."
    ],
    "Updates": [
        "检查更新",
        "更新",
        "업데이트",
        "Обновления"
    ],
    "Verify / Repair Model": [
        "校验 / 修复模型",
        "モデルの検証 / 修復",
        "모델 검증 / 복구",
        "Проверить / Восстановить модель"
    ],
    "Version": [
        "版本",
        "バージョン",
        "버전",
        "Версия"
    ],
    "VoxGo First-Run Setup": [
        "VoxGo 首次启动向导",
        "VoxGo 初回設定",
        "VoxGo 초기 설정",
        "Первоначальная настройка VoxGo"
    ],
    "VoxGo is still running. Click the tray icon or press {0} to restore the overlay.": [
        "VoxGo 仍在运行。点击托盘图标或按 {0} 恢复浮窗。",
        "VoxGoは引き続き実行中です。トレイアイコンをクリックするか{0}で浮動ウィンドウを戻せます。",
        "VoxGo는 계속 실행 중입니다. 트레이 아이콘을 누르거나 {0}로 오버레이를 다시 표시하세요.",
        "VoxGo продолжает работать. Нажмите значок трея или {0}, чтобы вернуть оверлей."
    ],
    "Warning": [
        "警告",
        "警告",
        "경고",
        "Предупреждение"
    ],
    "What should the close button do?": [
        "关闭按钮要执行什么操作？",
        "閉じるボタンの動作を選んでください",
        "닫기 버튼의 동작을 선택하세요",
        "Что должна делать кнопка закрытия?"
    ],
    "Window Opacity": [
        "整体透明度",
        "ウィンドウの不透明度",
        "창 불투명도",
        "Непрозрачность окна"
    ],
    "Yes": [
        "是",
        "はい",
        "예",
        "Да"
    ],
    "You are on the latest version": [
        "当前已是最新版本",
        "最新バージョンを使用しています",
        "최신 버전입니다",
        "Установлена последняя версия"
    ],
    "[Incomplete translation] The provider reached the output limit. Partial translation was not displayed. Check max_tokens.": [
        "[翻译不完整] 服务商达到输出上限，未显示截断译文。请检查 max_tokens 设置。",
        "[翻訳が不完全です] サービスの出力上限に達したため、途中の翻訳は表示しません。max_tokens設定を確認してください。",
        "[불완전한 번역] 서비스의 출력 한도에 도달하여 잘린 번역을 표시하지 않았습니다. max_tokens 설정을 확인하세요.",
        "[Неполный перевод] Достигнут лимит вывода сервиса. Обрезанный перевод не показан. Проверьте max_tokens."
    ],
    "[Not recognized] Select a multilingual Whisper model for this language; English-only .en models cannot be used.": [
        "[未识别] 此语言需要多语言 Whisper 模型，不能使用 .en 英语专用模型。Select a multilingual Whisper model for this language.",
        "[認識できません] この言語には多言語Whisperモデルが必要です。英語専用の.enモデルは使用できません。",
        "[인식 안 됨] 이 언어에는 다국어 Whisper 모델이 필요합니다. 영어 전용 .en 모델은 사용할 수 없습니다.",
        "[Не распознано] Для этого языка нужна многоязычная модель Whisper; английские модели .en не подходят."
    ],
    "[Not translated] Configure an OpenAI-compatible API key in Settings.": [
        "[未翻译] API Key 未配置，请在设置里填写 OpenAI 兼容 API Key",
        "[未翻訳] 設定でOpenAI互換APIキーを入力してください。",
        "[번역 안 됨] 설정에서 OpenAI 호환 API 키를 입력하세요.",
        "[Не переведено] Укажите ключ совместимого API OpenAI в настройках."
    ],
    "[Not translated] Offline supports English ↔ Chinese only. Select an online provider and configure your API key for Japanese/Korean/Russian.": [
        "[未翻译] 离线翻译仅支持英语 ↔ 中文；日/韩/俄相关方向需自行选择在线服务并配置 API Key。Offline supports English ↔ Chinese only.",
        "[未翻訳] オフラインは英語 ↔ 中国語のみ対応します。日・韓・露にはオンラインサービスとAPIキーを設定してください。",
        "[번역 안 됨] 오프라인은 영어 ↔ 중국어만 지원합니다. 일본어·한국어·러시아어에는 온라인 서비스와 API 키를 설정하세요.",
        "[Не переведено] Офлайн доступен только английский ↔ китайский. Для японского, корейского и русского выберите онлайн-сервис и настройте ключ API."
    ],
    "[Not translated] Unsupported direction. Online source and target must differ and be English, Mandarin Chinese, Japanese, Korean or Russian.": [
        "[未翻译] 不支持此语言方向。Supported online languages: English, Mandarin Chinese, Japanese, Korean and Russian; source and target must differ.",
        "[未翻訳] 非対応の方向です。オンラインでは英語、中国語（普通話）、日本語、韓国語、ロシア語の異なる2言語を選択してください。",
        "[번역 안 됨] 지원하지 않는 방향입니다. 온라인 원본과 대상은 영어, 중국어(보통화), 일본어, 한국어, 러시아어 중 서로 다른 언어여야 합니다.",
        "[Не переведено] Направление не поддерживается. Выберите разные исходный и целевой языки: английский, китайский (путунхуа), японский, корейский или русский."
    ],
    "[Translation error {0}] {1}": [
        "[翻译错误 {0}] {1}",
        "[翻訳エラー {0}] {1}",
        "[번역 오류 {0}] {1}",
        "[Ошибка перевода {0}] {1}"
    ],
    "[Translation failed] {0}": [
        "[翻译失败] {0}",
        "[翻訳失敗] {0}",
        "[번역 실패] {0}",
        "[Сбой перевода] {0}"
    ],
    "[Translation timed out] The API request exceeded {0} seconds. Check the network or Google Cloud Translation status.": [
        "[翻译超时] API 请求超过 {0} 秒，请检查网络或 Google Cloud Translation 状态",
        "[翻訳タイムアウト] API要求が{0}秒を超えました。ネットワークまたはGoogle Cloud Translationの状態を確認してください。",
        "[번역 시간 초과] API 요청이 {0}초를 넘었습니다. 네트워크 또는 Google Cloud Translation 상태를 확인하세요.",
        "[Тайм-аут перевода] Запрос API превысил {0} секунд. Проверьте сеть или Google Cloud Translation."
    ],
    "[Translation timed out] The API request exceeded {0} seconds. Check the network or provider status.": [
        "[翻译超时] API 请求超过 {0} 秒，请检查网络或服务商状态",
        "[翻訳タイムアウト] API要求が{0}秒を超えました。ネットワークまたはサービスの状態を確認してください。",
        "[번역 시간 초과] API 요청이 {0}초를 넘었습니다. 네트워크 또는 서비스 상태를 확인하세요.",
        "[Тайм-аут перевода] Запрос API превысил {0} секунд. Проверьте сеть или состояние сервиса."
    ],
    "no": [
        "否",
        "いいえ",
        "아니요",
        "нет"
    ],
    "yes": [
        "是",
        "はい",
        "예",
        "да"
    ],
    "{0} (unsupported)": [
        "{0}（不支持）",
        "{0}（非対応）",
        "{0}(지원 안 됨)",
        "{0} (не поддерживается)"
    ],
    "{0} / {1} MB": [
        "{0} / {1} MB",
        "{0} / {1} MB",
        "{0} / {1} MB",
        "{0} / {1} МБ"
    ],
    "{0} real-time game voice translation overlay": [
        "{0} 游戏语音实时翻译浮窗",
        "{0} ゲーム音声リアルタイム翻訳",
        "{0} 실시간 게임 음성 번역",
        "{0} — перевод игрового голоса в реальном времени"
    ],
    "{0}. Current {1} dBFS, peak {2} dBFS.": [
        "{0}。当前 {1} dBFS，峰值 {2} dBFS。",
        "{0}。現在 {1} dBFS、ピーク {2} dBFS。",
        "{0}. 현재 {1} dBFS, 피크 {2} dBFS.",
        "{0}. Текущий уровень {1} dBFS, пик {2} dBFS."
    ],
    "{0}; loading the recognition engine": [
        "{0}，正在加载识别引擎",
        "{0}、認識エンジンを読み込み中",
        "{0}, 인식 엔진 로딩 중",
        "{0}; загрузка движка распознавания"
    ],
    "Direction: {0} → {1}\nMobile: {2}": [
        "当前方向: {0} → {1}\n手机端: {2}",
        "現在の方向: {0} → {1}\nモバイル: {2}",
        "현재 방향: {0} → {1}\n모바일: {2}",
        "Направление: {0} → {1}\nТелефон: {2}"
    ],
    "custom / not shared": [
        "自定义 / 不分享",
        "カスタム / 非公開",
        "사용자 지정 / 비공개",
        "своя / не передаётся"
    ],
    "Custom endpoint: {0}": [
        "自定义 Endpoint: {0}",
        "カスタムエンドポイント: {0}",
        "사용자 지정 엔드포인트: {0}",
        "Свой адрес: {0}"
    ],
    "Auto (GPU first)": [
        "自动（GPU 优先）",
        "自動（GPU優先）",
        "자동(GPU 우선)",
        "Авто (сначала GPU)"
    ],
    "Hu&e:": [
        "色调:",
        "色相:",
        "색조:",
        "Тон:"
    ],
    "&Sat:": [
        "饱和度:",
        "彩度:",
        "채도:",
        "Насыщенность:"
    ],
    "&Val:": [
        "明度:",
        "明度:",
        "명도:",
        "Яркость:"
    ],
    "&Red:": [
        "红:",
        "赤:",
        "빨강:",
        "Красный:"
    ],
    "&Green:": [
        "绿:",
        "緑:",
        "초록:",
        "Зелёный:"
    ],
    "Bl&ue:": [
        "蓝:",
        "青:",
        "파랑:",
        "Синий:"
    ],
    "A&lpha channel:": [
        "透明度:",
        "アルファ値:",
        "알파 채널:",
        "Альфа-канал:"
    ],
    "&HTML:": [
        "HTML:",
        "HTML:",
        "HTML:",
        "HTML:"
    ],
    "on": [
        "开启",
        "オン",
        "켜기",
        "вкл."
    ],
    "off": [
        "关闭",
        "オフ",
        "끄기",
        "выкл."
    ],
    "Recognition fell back to CPU": [
        "识别设备已降级到 CPU",
        "認識デバイスをCPUに切り替えました",
        "인식 장치가 CPU로 전환됨",
        "Распознавание переключено на CPU"
    ],
    "Language limitation": [
        "语言能力限制 / Language limitation",
        "言語の制限",
        "언어 지원 제한",
        "Ограничение языка"
    ],
    "Translation service error": [
        "翻译服务异常",
        "翻訳サービスのエラー",
        "번역 서비스 오류",
        "Ошибка сервиса перевода"
    ],
    "Starting": [
        "正在启动",
        "起動中",
        "시작 중",
        "Запуск"
    ],
    "The overlay is visible. Loading speech recognition and translation in the background.": [
        "浮窗已显示，正在后台加载语音识别和翻译服务",
        "浮動ウィンドウを表示しました。音声認識と翻訳をバックグラウンドで読み込んでいます。",
        "오버레이가 표시되었습니다. 음성 인식과 번역 서비스를 백그라운드에서 로딩 중입니다.",
        "Оверлей показан. Распознавание и перевод загружаются в фоне."
    ],
    "First startup": [
        "首次启动",
        "初回起動",
        "첫 실행",
        "Первый запуск"
    ],
    "Please test the translation service and audio device first.": [
        "请先完成翻译接口和音频设备测试",
        "先に翻訳サービスと音声デバイスをテストしてください。",
        "먼저 번역 서비스와 오디오 장치를 테스트하세요.",
        "Сначала проверьте сервис перевода и аудиоустройство."
    ],
    "Error: {0}": [
        "错误: {0}",
        "エラー: {0}",
        "오류: {0}",
        "Ошибка: {0}"
    ],
    "Audio capture failed to start. VoxGo is still running but cannot recognize game audio yet.\nEnable Stereo Mix in Windows Sound Settings, or install/select a virtual audio device that captures system audio, then restart VoxGo.\nError: {0}": [
        "音频采集启动失败，程序已继续运行，但暂时不会识别游戏声音。\n请在 Windows 声音设置里启用“立体声混音 / Stereo Mix”，或安装/选择可采集系统声音的虚拟声卡后重启本程序。\n错误: {0}",
        "音声キャプチャを開始できませんでした。VoxGoは動作中ですが、ゲーム音声を認識できません。\nWindowsのサウンド設定で「Stereo Mix」を有効にするか、システム音声を取得できる仮想デバイスを導入・選択してVoxGoを再起動してください。\nエラー: {0}",
        "오디오 캡처를 시작하지 못했습니다. VoxGo는 실행 중이지만 아직 게임 소리를 인식할 수 없습니다.\nWindows 소리 설정에서 Stereo Mix를 켜거나 시스템 소리를 캡처하는 가상 오디오 장치를 설치·선택한 후 VoxGo를 다시 시작하세요.\n오류: {0}",
        "Не удалось начать захват звука. VoxGo работает, но пока не распознаёт звук игры.\nВключите Stereo Mix в настройках звука Windows или установите/выберите виртуальное аудиоустройство с захватом системного звука, затем перезапустите VoxGo.\nОшибка: {0}"
    ],
    "CUDA model loading failed; switched to CPU. Failed configuration: compute_type={0}. Error: {1}": [
        "CUDA 模型加载失败，已自动降级到 CPU。失败配置: compute_type={0}。错误: {1}",
        "CUDAモデルを読み込めなかったためCPUに切り替えました。失敗した設定: compute_type={0}。エラー: {1}",
        "CUDA 모델 로딩에 실패하여 CPU로 전환했습니다. 실패한 설정: compute_type={0}. 오류: {1}",
        "Не удалось загрузить модель CUDA; выполнен переход на CPU. Параметр: compute_type={0}. Ошибка: {1}"
    ],
    "CUDA failed during recognition. This session switched to CPU. Check that the CUDA DLLs on your computer or bundled with the app are complete.": [
        "CUDA 运行时在识别过程中失败，本次会话已自动降级到 CPU。请检查本机或 App 随包的 CUDA DLL 是否完整。",
        "認識中にCUDAが失敗したため、このセッションではCPUに切り替えました。PCまたはアプリ同梱のCUDA DLLが揃っているか確認してください。",
        "인식 중 CUDA 오류가 발생하여 이 세션은 CPU로 전환되었습니다. PC 또는 앱에 포함된 CUDA DLL이 완전한지 확인하세요.",
        "Ошибка CUDA при распознавании. Сеанс переключён на CPU. Проверьте целостность DLL CUDA на компьютере или в комплекте приложения."
    ],
    "Custom Hugging Face Endpoint: {0}": [
        "自定义 Hugging Face Endpoint: {0}",
        "カスタムHugging Faceエンドポイント: {0}",
        "사용자 지정 Hugging Face 엔드포인트: {0}",
        "Свой адрес Hugging Face: {0}"
    ],
    "Change the model download source in Settings and restart; ModelScope is recommended in mainland China. If VoxGo has exited, edit whisper.model_download_source in user_settings.json or config.json before restarting, or use the Full package.": [
        "可以在设置里切换模型下载源后重启；大陆网络优先选择 ModelScope 国内源。如果程序已退出，也可以编辑 user_settings.json 或 config.json 里的 whisper.model_download_source 后再启动，或改用 full 包。",
        "設定でダウンロード元を切り替えて再起動してください。中国本土ではModelScopeを推奨します。終了済みの場合はuser_settings.jsonまたはconfig.jsonのwhisper.model_download_sourceを編集して再起動するか、Full版をご利用ください。",
        "설정에서 모델 다운로드 소스를 바꾸고 다시 시작하세요. 중국 본토에서는 ModelScope를 권장합니다. 이미 종료했다면 user_settings.json 또는 config.json의 whisper.model_download_source를 수정한 뒤 시작하거나 Full 패키지를 사용하세요.",
        "Смените источник моделей в настройках и перезапустите приложение; в материковом Китае рекомендуется ModelScope. Если VoxGo закрыт, измените whisper.model_download_source в user_settings.json или config.json, либо используйте пакет Full."
    ],
    "API Key": [
        "API Key",
        "APIキー",
        "API 키",
        "Ключ API"
    ],
    "[Not translated] Configure a Google Cloud Translation API key in Settings.": [
        "[未翻译] API Key 未配置，请在设置里填写 Google Cloud Translation API Key",
        "[未翻訳] 設定でGoogle Cloud Translation APIキーを入力してください。",
        "[번역 안 됨] 설정에서 Google Cloud Translation API 키를 입력하세요.",
        "[Не переведено] Укажите ключ Google Cloud Translation API в настройках."
    ],
    "[Empty translation] {0}": [
        "[翻译为空] {0}",
        "[翻訳結果が空です] {0}",
        "[번역 결과 없음] {0}",
        "[Пустой перевод] {0}"
    ],
    "Google Translation API returned an error": [
        "Google Translation API 返回错误",
        "Google Translation APIがエラーを返しました",
        "Google Translation API가 오류를 반환했습니다",
        "Google Translation API вернул ошибку"
    ],
    "Offline translation supports English and Chinese only": [
        "离线翻译仅支持英语和中文",
        "オフライン翻訳は英語と中国語のみ対応します",
        "오프라인 번역은 영어와 중국어만 지원합니다",
        "Офлайн-перевод поддерживает только английский и китайский"
    ],
    "Offline translation model is not ready; download it in Settings first": [
        "离线翻译模型未就绪，请先在设置中下载",
        "オフライン翻訳モデルが未準備です。先に設定からダウンロードしてください",
        "오프라인 번역 모델이 준비되지 않았습니다. 먼저 설정에서 다운로드하세요",
        "Модель офлайн-перевода не готова; сначала скачайте её в настройках"
    ],
    "Offline translation input is too long (maximum 256 tokens including language tag and EOS)": [
        "离线翻译输入过长（包括语言标记和EOS最多256 tokens）",
        "オフライン翻訳の入力が長すぎます（言語タグとEOSを含め最大256トークン）",
        "오프라인 번역 입력이 너무 깁니다(언어 태그와 EOS 포함 최대 256토큰)",
        "Слишком длинный текст для офлайн-перевода (не более 256 токенов, включая тег языка и EOS)"
    ],
    "Download failed. Switch the download source and retry: {0}": [
        "下载失败，请切换下载源后重试：{0}",
        "ダウンロードに失敗しました。ダウンロード元を切り替えて再試行してください: {0}",
        "다운로드에 실패했습니다. 다운로드 소스를 바꾸고 다시 시도하세요: {0}",
        "Ошибка загрузки. Смените источник и повторите попытку: {0}"
    ],
    "Download timed out or the connection failed. Switch the download source and retry: {0}": [
        "下载超时或网络连接失败，请切换下载源后重试：{0}",
        "ダウンロードがタイムアウトしたか接続に失敗しました。ダウンロード元を切り替えて再試行してください: {0}",
        "다운로드 시간이 초과되었거나 연결에 실패했습니다. 소스를 바꾸고 다시 시도하세요: {0}",
        "Истекло время загрузки или произошёл сбой соединения. Смените источник и повторите попытку: {0}"
    ]
}

from voxgo.i18n_experience import MESSAGES as EXPERIENCE_MESSAGES

MESSAGES.update(EXPERIENCE_MESSAGES)
from voxgo.i18n_detection import MESSAGES as DETECTION_MESSAGES

MESSAGES.update(DETECTION_MESSAGES)

QT_MESSAGES = frozenset(['&Abort', '&Add to Custom Colors', '&Apply', '&Basic colors', '&Cancel', '&Close', '&Custom colors', '&Discard', '&Green:', '&HTML:', '&Ignore', '&No', '&OK', '&Open', '&Red:', '&Retry', '&Sat:', '&Save', '&Val:', '&Yes', 'A&lpha channel:', 'Abort', 'Apply', 'Bl&ue:', 'Cancel', 'Close', 'Discard', 'Hu&e:', 'Ignore', 'No', 'OK', 'Open', 'Reset', 'Restore Defaults', 'Retry', 'Save', 'Select Color', 'Yes'])

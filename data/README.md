# Воспроизведение данных Green-NDVI

Python 3.12+; из корня проекта:
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate; Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
python scripts/collect_landsat.py
python scripts/collect_nominatim.py
python scripts/analyze.py
python scripts/plan.py
python scripts/validate_data.py
pytest -q
```
Нужен интернет только для получения снимков, границ и картографической подложки. Загружаются пространственные окна пяти TIFF, а не целая сцена. Сеть и открытые сервисы могут отказать; ошибки не маскируются под успешный анализ.

Landsat: по умолчанию загружается точный item из provenance/scene.json — LC09_L2SP_171021_20250708_02_T1, окно bbox [48.85,55.55,49.45,56.0]. Для иной даты нужны явные --scene-id и --output-dir; несовпадение ID в кэше вызывает ошибку.

Nominatim: один запрос в секунду, результаты кэшируются; семь районов перечислены в scripts/collect_nominatim.py. Ответы — provenance/boundary-*.json. Overpass пробовался и вернул ошибку; резервный Nominatim сработал.

raw/ — исходные TIFF, не хранится в Git; processed/ — небольшие итоговые растры, GPKG, GeoJSON, CSV и JSON; provenance/ — метаданные и контрольные суммы. manual/ не используется: таблица населения из учебного AquaMap удалена, население не анализируется.

Проверка provenance: scripts/provenance.py создаёт SHA-256 для входов и результатов. Чтобы повторить именно опубликованный расчёт, сверяйте хеши, а не только имя сцены.

© участники OpenStreetMap, https://www.openstreetmap.org/copyright (ODbL). Снимок: USGS Landsat 9 Collection 2 L2. Производные границы и таблицы со связью с OSM распространяются по ODbL; код — по лицензии репозитория, отдельная лицензия кода пока не установлена.

## Дополнительные проверки
~~~bash
python scripts/compare_scenes.py
python scripts/prepare_candidate_review.py
python scripts/sprint_costs.py
~~~
compare_scenes сохраняет второй item в provenance/comparison-scene.json; последующие запуски повторяют именно его. Сырые окна второй даты находятся в data/raw/comparison/ и не коммитятся. Итоги: scene_comparison.json, comparison_district_statistics.csv и coverage_breakdown.csv. Доля валидной суши использует воду из QA, а не наземный эталон. Сравнение приоритетных пикселей — на общей валидной области после выравнивания сеток; P75 вычислен отдельно для каждой даты.

prepare_candidate_review создаёт детерминированную выборку для независимого анализа, а не заполняет результаты проверки. Перед повторным запуском сохраните заполненный участником CSV отдельным коммитом: генератор отказывается перезаписывать таблицу, если уже есть отметка проверки или имя проверяющего.

Проверка воспроизводимости чисел: python scripts/check_reproduction.py. Эталон районной таблицы из коммита 19aa6fb сохранён в provenance/baseline_district_statistics.csv; сравнение по osm_id, абсолютный допуск 1e-6. Исторический checksums.json сохранён, поскольку служебные байты контейнеров могут отличаться при другой версии библиотек. Для второй сцены точный item и результаты сохраняются отдельно.

## Защита основного кэша (21.12.2026)
Чужой ID сцены запрещён в основном data/raw до сетевых запросов и записи, даже с --refresh и при указании того же каталога через относительный/абсолютный путь с «..». Для другой сцены укажите отдельный каталог, например --scene-id LC09_L2SP_171021_20250606_02_T1 --output-dir data/raw/comparison/data/raw. Сохранность маркера scene.json и пяти исходных TIFF проверена регрессионными тестами; загрузка иной сцены в отдельный каталог проверена на синтетических TIFF без сети.

## Независимый повтор одной командой
После установки requirements-dev.txt из корня проекта:
~~~bash
python scripts/verify_reproduction.py --output-dir ../ndvi-independent-check
~~~
Папка назначения должна быть пустой и вне исходного checkout. Помощник заново скачивает закреплённый Landsat, восстанавливает границы из закреплённых provenance-снимков OSM, считает показатели и проверяет их по эталону. Окружение Python используется текущее; это не автоматическое создание нового venv. Результаты: reproduction_verification.json и reproduction.log в указанной папке. Оператор должен сам просмотреть результат и указать, кто и когда запускал команду.

[Предварительная проверка 30 точек плюс 3 дополнения](../docs/assistant-point-assessment.md). Отдельный CSV candidate_assistant_assessment_33.csv содержит выводы ИИ и пустые human_* поля; candidate_review_30.csv не изменён. Проверяющий сверяет источники, подтверждает/исправляет выводы и оформляет собственный PR.

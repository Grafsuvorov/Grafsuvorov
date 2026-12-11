Code: 497. DB::Exception: viz_superset_click_dev: Not enough privileges. To execute this query, it's necessary to have the grant INSERT(port_code, russian_port_terminal_code, dt_shipment, comment_text, created_by) ON dm.transportation_alumina_shipment_from_port_comments_input. (ACCESS_DENIED) (version 24.3.3.102 (official build))

Ввод комментариев в таблицу комментариев то срабатывает, то нет. На проде не воспроизводится: там подключение идёт к конкретной ноде.

Гипотеза (требует проверки): на DEV нод несколько, и права на вставку есть не на всех. Из-за этого комментарий то вводится, то нет.

Текст ошибки:

Воспроизведение:

Открыть на DEV таблицу с вводом комментариев https://devta.bi.dwh.rusal.com/superset/dashboard/LE0022/
Ввести комментарий и сохранить.
Повторить несколько раз - иногда сохраняется, иногда ошибка прав.

UVM topology viewer の確認に使ったファイル

feat_tb.sv            確認用のテストベンチ。メッセージ、config_db の設定ミス、効かない factory override、
                      未接続ポート、レジスタモデルを意図的に含む
uvm_dpi_verilator.cc  Verilator で UVM のコマンドライン処理と正規表現のDPIを使うための取りまとめ
stub/veriuser.h       uvm_dpi.h が読み込む veriuser.h の代わりに置く空のファイル (Verilator には無いため)
build_and_run.sh      ビルドと実行の手順
sample_variant.json   階層を一部変えた実行のJSON (差分の比較元に使える)
sample_variant.log    同じ実行のログ
sample_hang.log       objection を保持したまま、タイムアウトで終わる実行のログ

uvm_topology_sample_v3.json と uvm_topology_sample_v3.log は、このテストベンチの通常の実行の出力。

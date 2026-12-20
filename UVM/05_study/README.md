# UVM topology viewer

UVMのコンポーネント階層を、起点と深さを指定しながらグラフィカルに確認するための自作ツールです。版4で、VIPをベンダーごと(Cadence、Synopsys、Siemens、Avery)に判定できるようにしました。版3では、同じログから分かる確認事項(エラー、config_db、factory、objection、未接続ポート)の重ね表示、2つの階層の差分、担当ごとの色分け、レジスタモデル、プラス引数の生成、Markdownの書き出しを加えました。

| ファイル | 役割 |
|---|---|
| `uvm_topology_viewer.html` | ビューア本体。HTML 1ファイルで、インストール・外部通信なし |
| `uvm_topo_dump_pkg.sv` | 階層、TLM接続、レジスタモデルをJSONで出力するSystemVerilogパッケージ(任意) |
| `uvm_topology_sample_v3.json` / `uvm_topology_sample_v3.log` | 確認用テストベンチの実際の出力。2つを一緒に開くと、確認事項、未接続ポート、レジスタの表示を試せる |
| `uvm_topology_sample_vip_vendors.log` | 複数ベンダーのVIPを含む階層の表示確認用ログ。合成したもので、実製品の出力ではない。公開情報で確認できた型名は 6.1節の表のものだけで、それ以外の型名・ポート名・階層の構成は仮に置いたもの |
| `uvm_topology_viewer_verif.zip` | 確認用テストベンチ、ビルド手順、差分の比較元に使えるJSON (`sample_variant.json`)、終了しない例のログ (`sample_hang.log`) |

## 1. 全体の流れ

```mermaid
flowchart LR
  T["テスト<br>end_of_elaboration_phase"] -->|"uvm_top.print_topology()"| L["シミュレーションログ"]
  T -->|"dump_from_plusargs()"| J["uvm_topology.json"]
  R["実行中のメッセージ<br>config_db / objection のトレース"] --> L
  L --> V["uvm_topology_viewer.html"]
  J --> V
  B["別の実行のログ / JSON"] -->|"比較元"| V
  V --> F["確認事項の一覧と印"]
  V --> S["SVG / draw.io / Markdown"]
  V --> A["プラス引数"]
```

入力ごとに、使える機能が違います。

| 入力 | 階層 | 種別 | TLM接続・未接続ポート | レジスタモデル | エラー・警告 | config_db | factory | objection |
|---|---|---|---|---|---|---|---|---|
| シミュレーションログ | 表示できる | 名前から推定 | 表示できない | 表示できない | 読める | トレースがあれば読める | 一覧があれば読める | トレースがあれば読める |
| `uvm_topo_dump_pkg` のJSON | 表示できる | 基底クラスで判定 | 表示できる | `+UVM_TOPO_REGS` があれば表示できる | ログを重ねる | ログを重ねる | ログを重ねる | ログを重ねる |

## 2. 準備 (SV側)

ログだけを使う場合、SVの変更は不要です。JSONやトレースを使う場合は、`uvm_topo_dump_pkg.sv` をコンパイル対象に加え、次の2か所を追加します。

```systemverilog
// <IP名>_base_test
virtual function void end_of_elaboration_phase( uvm_phase phase );
  super.end_of_elaboration_phase( phase );
  uvm_top.print_topology();
  uvm_topo_dump_pkg::uvm_topo_dumper::dump_from_plusargs();
endfunction
```

```systemverilog
// tb_top の initial の先頭 (最初の uvm_config_db::set より前)
initial begin
  uvm_topo_dump_pkg::uvm_topo_dumper::trace_from_plusargs();
  // uvm_config_db # ( virtual interface ... )::set( null, ... );
  // run_test();
end
```

プラス引数が1つも無ければ、どちらも何もしません(確認済み)。

| プラス引数 | 意味 | ビューアでの用途 |
|---|---|---|
| `+UVM_TOPO_DUMP=<file>` | 階層とTLM接続をJSONで出力する | 階層、TLM接続、未接続ポート |
| `+UVM_TOPO_ROOT=<path>` | 起点にするコンポーネントのフルパス。省略時は全体 | 階層の一部だけを出力 |
| `+UVM_TOPO_DEPTH=<n>` | 起点から何段下まで出力するか。省略時は全て | 同上 |
| `+UVM_TOPO_REGS` | レジスタモデル(ブロック、レジスタ、フィールド、メモリ)もJSONへ出力する | レジスタの表示 |
| `+UVM_TOPO_FACTORY` | factory の override 一覧(`factory.print(0)`)をログへ出力する | factory override の確認 |
| `+UVM_CONFIG_DB_TRACE` | UVM標準。config_db の set / get をログへ出力する | config_db の確認 |
| `+UVM_OBJECTION_TRACE` | UVM標準。objection の増減をログへ出力する | 終了しないテストの調査 |

### UVM_NO_DPI の環境での注意

UVMは、コマンドラインの引数をDPI経由で読みます。`UVM_NO_DPI` を定義すると、その関数が空文字列を返す実装に置き換わるため([uvm_svcmd_dpi.svh L68](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/dpi/uvm_svcmd_dpi.svh#L68))、`+UVM_CONFIG_DB_TRACE` や `+uvm_set_verbosity` などUVM標準のプラス引数は効きません。Verilator + UVM 2020.3.1 で、`+uvm_set_verbosity` を付けても詳細度が変わらないことを確認しました。

このため `uvm_topo_dump_pkg` は、`+UVM_CONFIG_DB_TRACE` と `+UVM_OBJECTION_TRACE` を `$test$plusargs` でも調べ、UVMのAPI([turn_on_tracing](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/base/uvm_config_db.svh#L246)、[trace_mode](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/base/uvm_objection.svh#L173))でトレースを有効にします。DPIが使える環境で重ねて呼んでも害はありません。

Verilatorでも、UVM標準のプラス引数を効かせる方法があります。`UVM_NO_DPI` の代わりに `UVM_HDL_NO_DPI` だけを定義し、UVM付属のコマンドライン用と正規表現用のDPIソースを `--vpi` 付きでリンクします(手順は `uvm_topology_viewer_verif.zip` の `build_and_run.sh` と `uvm_dpi_verilator.cc`)。Verilatorが `vpi_get_vlog_info` を実装している([verilated_vpi.cpp](https://github.com/verilator/verilator/blob/v5.054/include/verilated_vpi.cpp))ためで、この構成で 7章の引数が実際に効くことを確認しました。HDLバックドア(`uvm_hdl_*`)は使えません。

## 3. 読み込み方

| 操作 | 動作 |
|---|---|
| 最初のファイルを開く | 階層として開く。ログなら、同じログからエラーや config_db などの情報も読み取る |
| JSONとログを一緒に選ぶ | JSONを階層に、ログをログ情報に使う |
| 階層を表示中に別のファイルを開く | 「ログ情報だけ重ねる」「比較元にする」「階層を入れ替える」から選ぶ |

読み込んだものは、右の欄の「読み込み中のデータ」に出ます。ログ情報と比較元は、そこから外せます。

## 4. 確認事項

「確認事項」を押すと、読み込んだ内容から分かったことの一覧を右の欄(スマートフォンでは下からのシート)に出します。項目を押すと、その要素へ移動します。図では、箱の見出しに印と件数を付けます。閉じている箱は、配下の件数も合わせて示します。「印」で表示を切り替えられます。

| 印 | 意味 | 元になる情報 |
|---|---|---|
| `E` (赤) | その要素が出した UVM_ERROR / UVM_FATAL の件数 | ログのメッセージ |
| `W` (黄) | その要素が出した UVM_WARNING の件数 | ログのメッセージ |
| `C` (紫) | config_db の取得の失敗や、届いていない設定 | `+UVM_CONFIG_DB_TRACE` |
| `F` (紫) | 効いていない factory override | `+UVM_TOPO_FACTORY` |
| `O` (紫) | ログの終わりまで保持されたままの objection | `+UVM_OBJECTION_TRACE` |
| `P` (紫)、ポートの `!` | 接続先や接続元の無いTLMポート | JSON |
| `OVR` (枠のみ) | factory override で差し替えられた要素 | `+UVM_TOPO_FACTORY` |

### 4.1 エラー・警告

UVMのメッセージは `重大度 ファイル(行) @ 時刻: 発生元 [ID] 本文` の形で出ます([uvm_report_server.svh L938](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/base/uvm_report_server.svh#L938))。発生元のフルパスから要素を特定します。

- シーケンスが出したメッセージは `シーケンサのパス@@シーケンス名` の形になる([L895](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/base/uvm_report_server.svh#L895))ので、シーケンサに付け、シーケンス名を添えます。
- 階層に無いパスは、最も近い上位の要素に付けます。`reporter` のように要素に対応しないものは、一覧にだけ出します。
- ログ末尾の集計(UVM Report Summary)と件数が合うかを照合し、結果を一覧の先頭に出します。
- 一覧に本文を残すのは4,000件までです。件数と印は、それを超えた分も数えます。

### 4.2 config_db

取得に失敗した get を、ログ中の set と突き合わせて理由を示します。

| 表示 | 条件 |
|---|---|
| 設定より先に取得 | 名前・型・階層が合う set が、その get より後の行にある |
| 型が合わない | 名前と階層は合うが、型が違う set がある |
| 階層名の打ち間違いの可能性 | 名前と型は合うが階層が合わず、その set がどの要素にも届いておらず、階層名の差が3文字以内 |
| 別の階層にだけ設定あり | 名前と型は合うが階層が合わない set がある(上の条件以外) |
| 届かない設定 | set の階層指定がどの要素にも一致せず、読まれた記録も無い |
| 取得の記録がない設定(参考) | 要素には届いているが、get の記録が無い |
| 未設定のまま取得(参考) | 失敗した get に、関係する set が1つも無い |

- 階層指定は、UVMと同じ規則(`*` は任意の文字列、`?` は1文字、`/` で囲めば正規表現)で照合します。
- `check_connection_relationships` など、UVMライブラリ自身の問い合わせ([uvm_port_base.svh L289](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/base/uvm_port_base.svh#L289))は、失敗が普通なので件数だけ示して省きます。
- フィールド自動設定のようにリソースを直接読む処理は get の記録が出ないため、「取得の記録がない設定」は参考扱いです。

### 4.3 factory override

`factory.print()` の表と、コマンドラインからの差し替えの通知([uvm_root.svh L968](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/base/uvm_root.svh#L968))を読み、階層と突き合わせます。

| 状態 | 条件 |
|---|---|
| 適用済み | 指定に合う要素が、差し替え後の型になっている |
| 一致する階層がない | インスタンス指定のパスに一致する要素が無い |
| 一致する要素はあるが、型が差し替わっていない | インスタンス指定のパスに一致する要素が、差し替え後の型ではない |
| 元の型のままの要素がある / 一部が元の型のまま | 型指定の差し替えがあるのに、元の型の要素が残っている |
| 階層に現れない型 | 元の型も差し替え後の型も階層に無い(シーケンスやアイテムなど) |

型指定の差し替えが効いていない要素は、factory を通さず `new` で生成している可能性があります。

### 4.4 objection

トレースから、要素ごとの保持数を追います。

- ログの終わりの時点で保持数が残っている要素を「保持中」として挙げます。`PH_TIMEOUT` で終わっていれば、その旨を示します。
- すべて解放されていれば、フェーズごとに最後に解放した要素と時刻を示します。そのフェーズの終了時刻を決めた要素です。
- シーケンスが保持している場合は、最も近い上位の要素(シーケンサ)に印を付けます。

### 4.5 未接続ポート

JSONの接続情報から判定します。

| 表示 | 条件 |
|---|---|
| 接続先がない | port / export の接続先が空 |
| 接続元がない | imp / export に、接続してきているポートが無い |
| 接続による書き込み元がない | `uvm_tlm_fifo` / `uvm_tlm_analysis_fifo` の `put_export` と `analysis_export` のどちらにも接続が無い |

- UVM標準の部品が内部に持つポート、および `rsp_port` `rsp_export` `seq_item_export` は、未使用が普通なので対象外です。
- FIFOの読み出し側は、メソッドを直接呼ぶ使い方が普通なので判定しません。
- 意図した未接続は、ポートを選んで「意図した未接続として扱う」を押すと、印と件数から外れます(そのブラウザに保存)。

## 5. 差分

階層を表示中に2つ目のファイルを開き、「比較元にする」を選びます。比較元に対する今の階層の違いを、色分け「差分」で示します。

| 表示 | 意味 |
|---|---|
| 緑、`追加` | 今の階層にだけある要素 |
| 赤の破線、`削除` | 比較元にだけある要素。今の階層の中の、元あった位置に描く |
| 黄、`変更` | 型が変わった要素。フィールドは値の変化も見る |

- 要素は、同じ親の下の名前で対応づけます。
- 「確認事項」の「差分」に、変更のかたまりごとの一覧を出します。「変更箇所だけ開く」で、変更を含む箱だけを開きます。
- ブロック単体と統合後のように最上位が違う場合は、要素を選んで「ここを比較の起点にする」を押します。比較元の側は、同じパス、同じ型、同じ名前の順に探して合わせます。
- 片方がJSONのときは、フィールドを比較から外します(JSONにはフィールドが無いため)。

## 6. 色分け

「色」で、箱の地色の基準を1つ選びます。種別(TST / ENV / AGT など)は、どの基準でも左端の帯と記号で示します。

### 6.1 由来とVIPとの境界

| 地色 | 由来 | 判定 |
|---|---|---|
| 白 | 自作クラス | 下の2つに当てはまらない型 |
| 青 | UVM標準クラス | 型名が `uvm_` で始まる |
| 橙 | VIPクラス | 型名が、いずれかのVIPベンダーのパターンに一致する |

既定のベンダーとパターンは次のとおりです。公開されている使用例で名前を確認できたものだけを入れています。

| ベンダー | パターン | 公開情報で確認できた名前 | 確認できていないこと |
|---|---|---|---|
| Cadence | `cdn*`, `denali*` | シーケンサ [`cdnAxiUvmSequencer`](https://blog.csdn.net/u012521321/article/details/104926650)、トランザクション [`denaliCdn_axiTransaction`](https://verificationacademy.com/forums/t/associative-array-of-class-type/36922)。Cadence のVIPが [Denali AXI VIP](https://community.cadence.com/cadence_technology_forums/f/functional-verification/49359/how-do-i-make-denali-axi-vip-print-summary-of-the-bursts-it-got-sent-during-a-test) と呼ばれていること | 型名が出ている2つの記事は、ベンダー名を書いていない(接頭辞と製品の呼び名からの対応付け)。エージェントやenvの型名。AXI以外のプロトコル |
| Synopsys | `svt_*` | [`svt_axi_master_agent`、`svt_axi_port_configuration`](https://synopsys.com/blogs/chip-design/mastering-uvm-axi-vip-usage.html) (Synopsys のブログ)、[`svt_ahb_system_env`](https://verificationacademy.com/forums/uvm/error-icttfc-incompatible-complex-type-usage-0) | AXI と AHB 以外のプロトコル |
| Siemens | `mvc_*` | [`mvc_agent`、`mvc_sequencer`、`mvc_driver`](https://design-reuse.com/articles/21730/ocp-multiview-verification-component-mvc.html) (Mentor の MVC。OVMの頃の記事)、[`mvc_config_base`](https://verificationacademy.com/forums/uvm/uvmerror-uvmtesttopenv0aximasteragentsequencer-sequence-item-and-agents-config-do-not-match) (Questa VIP) | Questa VIP には `mvc_` で始まらない型もある(同じ投稿の `axi_vip_config`)。エージェントがプロトコル別の型名で出る場合は、既定では一致しない |
| Avery | `apci_*`, `aucie*` | [`apci_device`、`aucie_bfm`](https://chipletsummit.com/proceeding_files/a0qVV000000Jrmz/20250123_A-201_Rodriguez.PDF) (Siemens の発表資料のテストベンチ例)。Avery のBFMのファイル名 [`apci_top_rc.sv`](https://www.intel.com/programmable/technical-pdfs/683477.pdf)。Avery VIP は現在 [Siemens の製品](https://eda.sw.siemens.com/en-US/ic/questa-one/verification-ip/pcie/) | 発表資料に製品名の記載はなく、`aucie` を Avery の UCIe VIP の型とするのは推定。UVMの階層にこの型名で出るか。PCIe と UCIe 以外のプロトコル。Intel の資料は検索結果の抜粋で確認し、本文は開けていない |

- VIPクラスのうち、親が同じベンダーのVIPの領域に入っていない最上位のものを境界とし、太枠とベンダー名の印を付けます。別のベンダーのVIPが中に入っている場合は、そこも境界にします。
- 「確認事項」の「VIPとの境界」に、ベンダーごとの境界の数と一覧を出します。Markdownの階層表では、由来の列にベンダー名を添えます。
- 「VIP内部」を切ると、どのベンダーのVIPも境界で閉じた箱にします。VIPを起点にした場合は中を表示します。
- 自作クラスを選ぶと、詳細欄に「この型をVIPとして扱う」が出ます。ベンダー名なしのVIP(印は `VIP`)として足します。

ベンダーとパターンは「分類設定」で変えられます。1行に1ベンダーを書きます。

```text
Cadence = cdn*, denali*
Synopsys = svt_*
Siemens = mvc_*
Avery = apci_*, aucie*
社内VIP = my_vip_*
old_vip_*
```

- `*` は任意の文字列で、大文字と小文字は区別しません。名前の無い行のパターンは、ベンダー名なしのVIPになります。
- 既定のパターンで確認できているのは、表の範囲までです。VIPの箱が自作クラスの色で出る場合は、ログに出ている型名を見て、そのベンダーの行にパターンを足してください。
- SmartDV や Truechip など上記以外のベンダーは、クラス名の規則を公開情報で確認できなかったため、既定には入れていません。同じように1行足してください。
- 版3までに保存した設定(パターンだけの一覧)は、そのまま引き継ぎます。変更していなければ新しい既定になり、変更していれば、その内容を残したうえで他のベンダーを足します。

### 6.2 担当

「分類設定」の「担当ごとのグループ」に、1行に1グループを書きます。

```text
A社 = uvm_test_top.tb_env.eth_env
B社 = *.pcie_env, pcie_*
```

- パターンは、階層のパスか型名のどちらかに一致すればよく、一致した要素とその配下がそのグループの担当になります。配下で別のグループに一致すれば、そこから切り替わります。
- グループの最上位に、太枠と名前の印を付けます。色は6色を順に使います。
- 設定はそのブラウザに保存します。Markdownの階層表にも「担当」の列が付きます。

### 6.3 差分

5章のとおりです。比較元を読み込むと選べます。

## 7. プラス引数の生成

要素を選んで「プラス引数」を押すと、その階層に向けた引数を作れます。

| 種類 | 生成される引数 | 実行して確認した結果 |
|---|---|---|
| ログの詳細度を上げる | `+uvm_set_verbosity=<パス>,<ID>,<詳細度>,time,0` と `<パス>.*` の2つ | 対象のドライバの UVM_HIGH のメッセージ3件が出る |
| 同上(フェーズの開始時) | `...,<詳細度>,run` | 同じく3件 |
| 同上(指定した時刻から) | `...,<詳細度>,time,15` | 時刻15以降の1件だけ出る |
| メッセージの扱いを変える | `+uvm_set_action=<パス>,<ID>,<重大度>,<扱い>` | `UVM_NO_ACTION` でエラーが3件から1件に減る。`UVM_DISPLAY\|UVM_EXIT` で最初の不一致の時刻25で終了する |
| 重大度を変える | `+uvm_set_severity=<パス>,<ID>,<元>,<変更後>` | エラー1件が警告になる |
| 型を差し替える | `+uvm_set_inst_override=<元の型>,<新しい型>,<パス>` または `+uvm_set_type_override=<元の型>,<新しい型>` | 対象の要素の型が変わり、ログに通知が出る |
| この階層だけダンプする | `+UVM_TOPO_DUMP` `+UVM_TOPO_ROOT` `+UVM_TOPO_DEPTH` など | 指定した階層だけが出力される |
| 調査用の出力を有効にする | `+UVM_CONFIG_DB_TRACE` `+UVM_OBJECTION_TRACE` `+UVM_TOPO_FACTORY` | トレースと一覧が出力される |

- 書式はUVMのソースのとおりです([verbosity L3589](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/base/uvm_component.svh#L3589)、[action L3629](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/base/uvm_component.svh#L3629)、[severity L3672](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/base/uvm_component.svh#L3672))。
- `+uvm_set_verbosity` は引数が4個か5個必要で、適用時期を省くと無視されます([uvm_cmdline_report.svh L205](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/base/uvm_cmdline_report.svh#L205))。3個の指定が警告つきで無視されることを確認しました。
- UVMの `*` は `.` もまたいで一致しますが、`<パス>.*` は `<パス>` 自身には一致しません。「この要素と配下」では2つの引数にしています。
- コンポーネントは、生成時に親の詳細度を引き継ぎます([uvm_component.svh L1801](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/base/uvm_component.svh#L1801))。「この要素のみ」を最初から適用すると、その後に作られる子にも効きます(確認済み)。その要素だけに限るには、適用時期を `run` などのフェーズか時刻にします(`run` の指定で子に効かないことを確認済み)。
- シェルが `*` や `|` を解釈しないよう、既定で引用符で囲みます。
- `UVM_NO_DPI` の環境では、UVM標準の引数は効きません(2章)。

## 8. 書き出し

| 形式 | 内容 |
|---|---|
| SVG | 現在の起点・深さ・開閉状態の図。色分けと印も含む |
| draw.io | 同じ図。ブロック表示では入れ子の親子関係を保つ。印は見出しの末尾に `[E2 C1]` の形で付ける |
| Markdown | 階層表(段、パス、型、種別、由来、担当、エラー、警告、差分、備考)、Mermaidの階層図、確認事項。レジスタの表示ではレジスタ表 |

Markdownは、表示中の要素だけか、起点以下のすべてかを選べます。Mermaidの図は箱(コンポーネント)だけを描き、選んでいる基準の色を付けます。

## 9. レジスタモデル

`+UVM_TOPO_REGS` を付けたJSONを開くと、「階層」「レジスタ」の切り替えが出ます。

- ブロック、レジスタ、メモリを箱で、フィールドを `名前 [ビット] アクセス` の札で示します。見出しの右にアドレスを付けます。
- レジスタを選ぶと、ビット割り当ての帯、フィールドごとのアクセスとリセット値を出します。
- 検索欄に `0x1004` のように書くと、アドレスで探せます。メモリは範囲に含まれるかで判定します。
- アドレスは、そのレジスタが属する最初のマップでの値です。アクセスは、マップでの権限を反映した値です(UVMの `get_access()` の仕様)。

## 10. 階層の指定方法

| やりたいこと | 操作 |
|---|---|
| 表示する深さを変える | 「深さ」の − / +、数値入力、または `[` `]` キー。「全て」で制限なし |
| 特定の階層だけを見る | ブロックをダブルクリック(その階層が起点になる) |
| 上の階層へ戻る | 外枠をダブルクリック、「起点」の ↑、パンくずの階層名、`U` キー |
| 一部だけ開閉する | ブロック左上の三角 |
| 目的の要素を探す | 検索欄に名前か型。`*` を含めるとフルパスへのワイルドカード |
| 細かい要素を隠す | 「ポート」「フィールド」「VIP内部」を切り替える |

深さの上限は固定値ではありません。「深さ」の右に出る `/ N段` は、起点より下にある階層の段数で、読み込んだデータ、起点、表示の切り替えに応じて変わります。読み込み直後は、表示要素が40個以内に収まる深さを自動で選びます。

## 11. 配置例

```text
<project名>/flow/makeflow/scripts/uvm_topology_viewer.html
<project名>/verif/<project名>/common/sim/vip/uvm_topo_dump/sv/uvm_topo_dump_pkg.sv
<project名>/verif/<project名>/doc/uvm_topology_viewer_README.md
```

`testbench.f` には、UVMパッケージの後、テストベンチのパッケージより前に `uvm_topo_dump_pkg.sv` を追加します。

## 12. 既存ツールとの比較

| ツール | 入力 | 出力 | 階層指定 | 導入 | 状況 |
|---|---|---|---|---|---|
| svdiag `uvmtopo.pl` | `print_topology()` のログ | Graphviz経由の静的な図、整形テキスト | `-name` / `-type` / `-value` で起点、`-max` で深さ | Perl + Graphviz | GPL-3.0、v1.0.0 (2026-03-01) |
| UVMTBVisualizer | `print_topology()` のログ | 対話的な入れ子ブロック図 | 個別の折りたたみと検索のみ | Node.js 20以上 + npm (Electron) | MIT、2026-08-04の初回コミットのみ |
| 本ビューア | ログ、JSON | 対話的なブロック図・ツリー、確認事項、差分、SVG、draw.io、Markdown | 起点・深さ・個別開閉、VIP境界での開閉 | HTML 1ファイル | 今回作成 |

- 上の2つのOSSは、リポジトリのソースとREADMEを読んで確認したもので、実行はしていません。
- 商用では Sigasi Visual HDL の UVM Topology View、AMIQ DVT の Verification Hierarchy View に同種の機能があります。

## 13. 確認結果

確認には、設定ミスなどを意図的に入れたテストベンチ(`feat_tb.sv`)を使いました。

| 項目 | 結果 |
|---|---|
| Verilator 5.054 + UVM 1800.2-2020.3.1 (`UVM_NO_DPI`) でビルド・実行 | 成功。JSON、config_db / objection のトレース、factory の一覧が出力される。プラス引数なしでは何も追加出力されない |
| 同 (コマンドラインと正規表現のDPIを有効にしたビルド) | 成功。7章の引数が効くことを、種類ごとに実行して確認 |
| `build_and_run.sh` を空のディレクトリから実行 | 成功。出力したJSONは同梱のサンプルと一致 |
| エラー・警告 | 読み取った件数(エラー3、警告6)がログ末尾の集計と一致。シーケンスのエラーがシーケンサに付く |
| config_db | テストベンチに入れた4種類のミス(取得が先、型違い、階層名の打ち間違い、届かない設定)を、それぞれの理由で検出 |
| factory override | 適用済み2件、階層名の打ち間違い1件、`new` で生成していて効かない1件、階層に現れない型1件を区別 |
| objection | 通常の実行では保持なしと最後の解放を表示。解放しない実行では、保持したままの2要素とタイムアウトを表示 |
| 未接続ポート | 接続先なし、接続元なし、書き込み元のないFIFOの3件を検出。UVM標準部品の内部ポートは対象外になる |
| 差分 | 階層を一部変えた実行との比較で、追加2、削除4、型の変更1を検出。同じ実行のログとJSONの比較では差分0 |
| レジスタモデル | ブロック2、レジスタ3、メモリ1、フィールド8を表示。アドレス検索、ビット割り当ての表示を確認 |
| VIPベンダーごとの判定 | Cadence、Synopsys、Siemens、Avery の型名を置いた確認用ログで、ベンダーごとの境界と印、VIP内部の開閉、設定の変更・保存・復元、版3の設定の引き継ぎを確認。各社の実際のログでは未確認 |
| 論理テスト (Node.js 22) | 既存40項目、版3の76項目、版4の24項目がすべて成功 |
| ブラウザテスト (Chrome 158、PC幅・スマートフォン幅・ダーク表示) | 版3の48項目、版4の13項目がすべて成功。スクリプトエラーなし |
| ページの再読み込み後の復元 | 読み込んだ階層・ログ・比較元、起点、深さ、選択、検索、入力欄が元に戻ることを確認 |
| draw.io 書き出し | mxGraph のコーデックで読み込めることを確認(29要素、入れ子28、接続線4)。draw.io 本体では未確認 |
| Mermaid | Mermaid 11.17.2 で構文解析と描画ができることを確認。GitHub上の表示は未確認 |
| 処理時間 (Node.js、2,422要素の階層と154,320行・26MBのログ) | 階層の読み込み約20ms、ログの解析約0.3秒、配置約10ms |
| Verilator の全警告 (`-Wall`) | `uvm_topo_dump_pkg.sv` に警告なし |
| UVM 1.2 | config_db と objection のトレースの書式をソースで確認し、その書式の行を読めることをテストで確認。シミュレーションは未実行 |
| Xcelium | 未実行(この環境にライセンスが無いため)。標準のSystemVerilogとUVMのAPIだけを使っている |
| 各社のVIPを含む実際のログ | 未確認 |

Verilator を PyPI の配布物で使う場合、この環境では生成コードのコンパイルに `-CFLAGS "-std=gnu++20"` の追加が必要でした。

## 14. 制約

- 確認事項は、UVM標準の書式のメッセージから読み取ります。独自のレポートサーバで書式を変えている場合は読めません。
- config_db の「取得の記録がない設定」と factory の判定は、ログと階層から分かる範囲の推定です。型指定の差し替えは、同じ型の要素が差し替えによるものか直接生成されたものかを区別できません。
- objection は、トレースが有効になった後の増減だけを追います。
- 未接続ポートの判定は、階層の一部だけをダンプしたJSONでは、範囲外からの接続を数えられません。全体をダンプしたJSONで確認してください。
- 差分は名前で対応づけるため、名前を変えた要素は削除と追加として出ます。
- 由来は型名だけで判定します。VIPのクラスを継承した自作クラスは「自作」になります。VIP側に含めたい場合は、その型名を「分類設定」に足すか、「この型をVIPとして扱う」を使ってください。
- VIPのうち、UVMのコンポーネントとして作られていない部品(モジュールやインタフェースのBFMなど)は、`print_topology()` に出ないため表示されません。
- 既定のVIPパターンは、公開されている使用例で確認できた接頭辞だけです(6.1節の表)。Questa VIP のように接頭辞の付かない型を持つVIPは、その型が自作クラスの色で出ます。
- `uvm_component_param_utils` で登録したパラメータ付きクラスは型名を定義しないため、ログには基底クラスの型名が出ます。
- 種別は、ログ入力では名前から推定します。インスタンス名が `monitor` `driver` などの語そのものなら、型名より優先します。
- 接続線は箱を避けて配線しないため、他の箱の上を通ることがあります。
- draw.io 書き出しは、ブラウザで開いたHTMLファイルからは `.drawio` として保存できます。Claude上のページではコピーのみです。
- Claude上のページは、新しい版に更新されると再読み込みになります。読み込んだ入力と表示の状態は自動で元に戻しますが、1つが60万文字を超える入力は戻しません(開き直してください)。

## 15. エビデンス対応表

| 外部エビデンス | 内容 | 成果物での該当箇所 |
|---|---|---|
| [uvm_report_server.svh L895, L938 (UVM 2020.3.1)](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/base/uvm_report_server.svh#L938) | メッセージの書式と、発生元に付く `@@` | ビューア `MSG_RE` `parseLogInfo()` `mapMessages()`、本書 4.1節 |
| [uvm_sequence_item.svh L507](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/seq/uvm_sequence_item.svh#L507) | シーケンスのメッセージには、シーケンスのパスが付く | ビューア `parseLogInfo()` の `seq`、本書 4.1節 |
| [uvm_config_db_implementation.svh L480, L215, L428](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/base/uvm_config_db_implementation.svh#L480) | config_db のトレースの書式 (`CFGDB/SET` `CFGDB/GET`) | ビューア `CFG_RE_NEW` `parseCfgLine()` `analyzeCfg()`、本書 4.2節 |
| [uvm_resource_db.svh L116 (UVM 1.2)](https://github.com/accellera/uvm/blob/UVM_1_2_RELEASE/distrib/src/base/uvm_resource_db.svh#L116) | UVM 1.2 の config_db のトレースの書式 | ビューア `CFG_RE_OLD` |
| [uvm_config_db.svh L246](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/base/uvm_config_db.svh#L246) | `uvm_config_db_options::turn_on_tracing()` | ダンプ `trace_from_plusargs()`、本書 2章 |
| [uvm_port_base.svh L289](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/base/uvm_port_base.svh#L289)、[uvm_sequencer_base.svh L105](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/seq/uvm_sequencer_base.svh#L105) | UVMライブラリ自身が問い合わせる設定名 | ビューア `UVM_INTERNAL_CFG`、本書 4.2節 |
| [uvm_factory.svh L1900, L1955, L2013](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/base/uvm_factory.svh#L1900) | `factory.print()` の表の構成 | ビューア `parseFactoryTable()` `analyzeFactory()`、ダンプ `print_factory()`、本書 4.3節 |
| [uvm_root.svh L968, L1006](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/base/uvm_root.svh#L968) | コマンドラインからの差し替えの通知 | ビューア `parseCmdOverride()` |
| [uvm_objection.svh L204, L173](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/base/uvm_objection.svh#L204) | objection のトレースの書式、`trace_mode()` | ビューア `OBJ_RE` `parseObjLine()` `analyzeObjections()`、ダンプ `trace_objections()`、本書 4.4節 |
| [uvm_objection.svh L174 (UVM 1.2)](https://github.com/accellera/uvm/blob/UVM_1_2_RELEASE/distrib/src/base/uvm_objection.svh#L174) | UVM 1.2 の objection のトレースの書式 | ビューア `OBJ_RE` (フェーズ名を発生元から取る処理) |
| [uvm_phase.svh L199, L581](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/base/uvm_phase.svh#L581)、[uvm_phase_hopper.svh L587](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/base/uvm_phase_hopper.svh#L587) | `find_by_name()` `get_objection()`、`PH_TIMEOUT` | ダンプ `trace_objections()`、ビューア `info.timeout` |
| [uvm_port_base.svh L97](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/base/uvm_port_base.svh#L97) | `get_provided_to()` (接続してきているポートの一覧) | ダンプ `port_json()` の `nfrom`、ビューア `analyzePorts()`、本書 4.5節 |
| [uvm_tlm_fifo_base.svh L164-L179](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/tlm1/uvm_tlm_fifo_base.svh#L164-L179)、[uvm_tlm_fifos.svh L282](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/tlm1/uvm_tlm_fifos.svh#L282) | FIFOが持つポートの名前 | ビューア `FIFO_WRITE`、本書 4.5節 |
| [uvm_component.svh L3589, L3629, L3672](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/base/uvm_component.svh#L3589) | `+uvm_set_verbosity` `+uvm_set_action` `+uvm_set_severity` の書式 | ビューア `buildPlusargs()`、本書 7章 |
| [uvm_cmdline_report.svh L205](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/base/uvm_cmdline_report.svh#L205) | `+uvm_set_verbosity` は引数が4個か5個必要 | ビューア `buildPlusargs()` の適用時期、本書 7章 |
| [uvm_component.svh L1801](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/base/uvm_component.svh#L1801) | コンポーネントは生成時に親の詳細度を引き継ぐ | ビューア `buildPlusargs()` の注記、本書 7章 |
| [uvm_dpi.svh L46-L50](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/dpi/uvm_dpi.svh#L46-L50)、[uvm_svcmd_dpi.svh L68](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/dpi/uvm_svcmd_dpi.svh#L68)、[uvm_svcmd_dpi.c L79](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/dpi/uvm_svcmd_dpi.c#L79) | `UVM_NO_DPI` ではコマンドラインを読めない。DPI版は `vpi_get_vlog_info` を使う | 本書 2章、`uvm_dpi_verilator.cc` |
| [verilated_vpi.cpp (Verilator v5.054)](https://github.com/verilator/verilator/blob/v5.054/include/verilated_vpi.cpp) | Verilatorの `vpi_get_vlog_info` の実装 | 本書 2章、`build_and_run.sh` |
| [uvm_reg_block.svh L302](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/reg/uvm_reg_block.svh#L302)、[uvm_reg.svh L283](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/reg/uvm_reg.svh#L283)、[uvm_reg_field.svh L201](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/reg/uvm_reg_field.svh#L201) | `get_root_blocks()` `get_address()` `get_access()` | ダンプ `dump_reg_block()` `dump_reg()`、本書 9章 |
| [uvm_root.svh L686](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/base/uvm_root.svh#L686) | `print_topology()` は `[UVMTOP]` のメッセージの後に表を出力する | ビューア `findHeader()` `parseTopologyLog()` |
| [uvm_object_defines.svh L417-L423](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/macros/uvm_object_defines.svh#L417-L423) | `uvm_component_param_utils` は型名を定義しない | 本書 14章、ビューア `inferOrigin()` |
| [Cadence フォーラムの投稿](https://community.cadence.com/cadence_technology_forums/f/functional-verification/49359/how-do-i-make-denali-axi-vip-print-summary-of-the-bursts-it-got-sent-during-a-test) | Cadence のVIPが「Denali AXI VIP」「Denali AHB VIP」と呼ばれること。型名は出ていない | ビューア `DEFAULT_VIP_VENDORS` の Cadence、本書 6.1節 |
| [CSDN の記事](https://blog.csdn.net/u012521321/article/details/104926650)、[Verification Academy の投稿](https://verificationacademy.com/forums/t/associative-array-of-class-type/36922) | AXI VIP の型名 `cdnAxiUvmSequencer` `denaliCdn_axiTransaction`。どちらの記事もベンダー名は書いていない | ビューア `DEFAULT_VIP_VENDORS` の Cadence、本書 6.1節 |
| [Synopsys のブログ記事](https://synopsys.com/blogs/chip-design/mastering-uvm-axi-vip-usage.html)、[Verification Academy の投稿](https://verificationacademy.com/forums/uvm/error-icttfc-incompatible-complex-type-usage-0) | Synopsys の AXI VIP は `svt_uvm_pkg` `svt_axi_uvm_pkg` を読み込み、エージェントは `svt_axi_master_agent`。AHB では `svt_ahb_system_env` を生成している | ビューア `DEFAULT_VIP_VENDORS` の Synopsys、本書 6.1節 |
| [design-reuse の記事](https://design-reuse.com/articles/21730/ocp-multiview-verification-component-mvc.html)、[Verification Academy の投稿](https://verificationacademy.com/forums/uvm/uvmerror-uvmtesttopenv0aximasteragentsequencer-sequence-item-and-agents-config-do-not-match) | Mentor (現 Siemens) の MVC は共通の `mvc_agent` を使い、`mvc_sequencer` `mvc_driver` を持つ。Questa VIP の設定の型は `mvc_config_base` で、プロトコル別の設定は `axi_vip_config` | ビューア `DEFAULT_VIP_VENDORS` の Siemens、本書 6.1節と14章 |
| [Chiplet Summit 2025 の発表資料](https://chipletsummit.com/proceeding_files/a0qVV000000Jrmz/20250123_A-201_Rodriguez.PDF)、[Intel AN-811](https://www.intel.com/programmable/technical-pdfs/683477.pdf)、[Siemens の製品ページ](https://eda.sw.siemens.com/en-US/ic/questa-one/verification-ip/pcie/) | Siemens の発表資料のテストベンチ例に `apci_device` `aucie_bfm` がある。Intel の資料は `apci_top_rc.sv` を Avery のBFMの最上位としている(検索結果の抜粋で確認)。Avery VIP は Siemens の製品 | ビューア `DEFAULT_VIP_VENDORS` の Avery、本書 6.1節 |
| [uvm_port_base.svh L58-L114](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/base/uvm_port_base.svh#L58-L114)、[uvm_component.svh L1500](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/base/uvm_component.svh#L1500)、[uvm_agent.svh L107](https://github.com/accellera-official/uvm-core/blob/2020.3.1/src/comps/uvm_agent.svh#L107) | `get_connected_to()`、`print_enabled`、`get_is_active()` | ダンプ `port_json()` `dump_node()` |
| [antmicro/verilator-uvm-example](https://github.com/antmicro/verilator-uvm-example)、[verilator (PyPI)](https://pypi.org/project/verilator/) | Verilator で UVM を動かす手順、確認に使った Verilator 5.054 | 本書 13章、`build_and_run.sh` |
| [svloghack/svdiag](https://github.com/svloghack/svdiag)、[anupkumarreddy/UVMTBVisualizer](https://github.com/anupkumarreddy/UVMTBVisualizer) | 既存OSSの機能と公開状況 | 本書 12章 |
| [mxgraph (npm)](https://www.npmjs.com/package/mxgraph)、[mermaid (npm)](https://www.npmjs.com/package/mermaid) | draw.io 形式とMermaidの確認に使用 | ビューア `buildDrawioText()` `mdMermaid()`、本書 13章 |
| [Sigasi UVM topology view](https://www.sigasi.com/manual/verifying-your-design/uvm/topology-view/)、[DVT Verification Hierarchy View](https://eda.amiq.com/documentation/vscode/sv/toc/views/verification-hierarchy-view.html) | 商用ツールの同種機能 | 本書 12章 |

## 16. 更新履歴

| 版 | 内容 |
|---|---|
| 4 | VIPをベンダーごとに判定するようにした。既定は Cadence、Synopsys、Siemens、Avery。境界の印にベンダー名を出し、設定は `名前 = パターン` の形で編集できる。版3までの設定は引き継ぐ。`uvm_topo_dump_pkg.sv` は変更なし |
| 3 | ログ情報の重ね表示(エラー・警告、config_db、factory override、objection)、未接続ポートの検出、2つの階層の差分、担当ごとの色分け、レジスタモデルの表示、プラス引数の生成、Markdownの書き出しを追加。2つ目以降のファイルの読み込み方を選べるようにした。`uvm_topo_dump_pkg.sv` に、レジスタモデルと接続元の数の出力、`+UVM_TOPO_REGS` `+UVM_TOPO_FACTORY`、`UVM_NO_DPI` の環境でのトレースの有効化を追加 |
| 2 | 由来(自作/UVM標準/VIP)による色分け、VIP境界の表示と「VIP内部」の開閉、VIP判定パターンの編集を追加。内蔵サンプルを削除し、読み込み前の画面を追加。深さの数値入力を追加 |
| 1 | 初版 |

# UVM Testbench Structure

## 1. UVM階層構造

```mermaid
flowchart TB
    TEST["sample_test<br/>uvm_test"]
    ENV["sample_env<br/>uvm_env"]

    CLK["clk_rst_env<br/>uvm_env"]
    DATA["data_env<br/>uvm_env"]

    AGENT["data_agent<br/>uvm_agent"]
    SB["data_scoreboard<br/>uvm_scoreboard"]

    SEQ["data_sequencer<br/>uvm_sequencer"]
    DRV["data_driver<br/>uvm_driver"]
    IMON["data_input_monitor<br/>uvm_monitor"]
    OMON["data_output_monitor<br/>uvm_monitor"]

    TEST --> ENV
    ENV --> CLK
    ENV --> DATA

    DATA --> AGENT
    DATA --> SB

    AGENT --> SEQ
    AGENT --> DRV
    AGENT --> IMON
    AGENT --> OMON
```

## 2. Transactionとデータの流れ

```mermaid
flowchart TB
    SEQ["data_sequence"]
    ITEM["data_item"]
    SQ["data_sequencer"]
    DRV["data_driver"]
    DUT["DUT"]

    IMON["data_input_monitor"]
    IITEM["data_input_item"]

    OMON["data_output_monitor"]
    OITEM["data_output_item"]

    SB["data_scoreboard"]
    FIFO["input_queue"]
    CMP["Expected / Actual Compare"]

    SEQ --> ITEM
    ITEM --> SQ
    SQ --> DRV
    DRV -->|"data_in / ivld"| DUT

    DUT --> IMON
    IMON --> IITEM
    IITEM -->|"analysis_port"| SB
    SB --> FIFO

    DUT --> OMON
    OMON --> OITEM
    OITEM -->|"analysis_port"| SB

    FIFO --> CMP
```

## 3. DUTとの接続関係

```mermaid
flowchart LR
    subgraph UVM["UVM Testbench"]
        DRV["data_driver"]
        IMON["data_input_monitor"]
        OMON["data_output_monitor"]
        SB["data_scoreboard"]
    end

    subgraph IF["sample_if"]
        IN["data_in / ivld"]
        OUT["data_out / ovld"]
        CLK["clk / rst_n"]
    end

    DUT["DUT"]

    DRV -->|"入力駆動"| IN
    IN --> DUT
    DUT --> OUT

    IN -.-> IMON
    OUT -.-> OMON

    IMON --> SB
    OMON --> SB

    CLK -.-> DRV
    CLK -.-> IMON
    CLK -.-> OMON
```
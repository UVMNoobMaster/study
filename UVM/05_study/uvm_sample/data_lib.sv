//----------------------------------------
// UVM ITEM
//----------------------------------------
class data_item extends uvm_sequence_item;
  `uvm_object_utils(data_item)

  rand logic [1:0] data_in;
  bit              last;

  function new(string name = "data_item");
    super.new(name);
  endfunction

endclass // data_item

//----------------------------------------
// UVM SEQUENCER
//----------------------------------------
class data_sequencer extends uvm_sequencer #(data_item);
  `uvm_component_utils(data_sequencer)

  function new(string name = "data_sequencer", uvm_component parent = null);
    super.new(name, parent);
  endfunction

endclass // data_sequencer

//----------------------------------------
// UVM DRIVER
//----------------------------------------
class data_driver extends uvm_driver #(data_item);
  `uvm_component_utils(data_driver)

  virtual sample_if vif;

  function new(string name = "data_driver", uvm_component parent = null);
    super.new(name, parent);
  endfunction

  function void build_phase(uvm_phase phase);
    super.build_phase(phase);
    `uvm_info("DRIVER", "data_driver.build_phase start", UVM_LOW)

    if (!uvm_config_db#(virtual sample_if)::get(this, "", "vif", vif))
      `uvm_fatal("DRIVER", "Virtual interface not found")
  endfunction

  task run_phase(uvm_phase phase);
    data_item item;
    `uvm_info("DRIVER", "data_driver.run_phase start", UVM_LOW)

    forever begin
      // SequencerからDriverへ次のトランザクション(data_item)を受け取る処理
      // Sequencerから次のトランザクションが渡されるまで待つ
      seq_item_port.get_next_item(item);
      `uvm_info("DRIVER", "data_driver.run_phase get_next_item", UVM_LOW)
      @(negedge vif.clk);
      vif.data_in = item.data_in;
      vif.ivld     = 1;

      // Sequenceで生成した数だけデータを流し終えたかlastを確認
      if (item.last) begin
        @(negedge vif.clk);
        vif.ivld = 0;
        `uvm_info("DRIVER", "data_driver.run_phase all data sent. ivld=0", UVM_LOW)
      end

      // Driverが受け取ったトランザクションの処理を完了したことをSequencerに通知
      // get_next_itemとitem_doneは2つでセット
      seq_item_port.item_done();

    end
  endtask
endclass // data_driver

//----------------------------------------
// UVM MONITOR
//----------------------------------------
class data_monitor extends uvm_monitor;
  `uvm_component_utils(data_monitor)

  virtual sample_if vif;

  function new(string name = "data_monitor", uvm_component parent = null);
    super.new(name, parent);
  endfunction

  function void build_phase(uvm_phase phase);
    super.build_phase(phase);
    `uvm_info("MONITOR", "data_monitor.build_phase start", UVM_LOW)

    if (!uvm_config_db#(virtual sample_if)::get(this, "", "vif", vif))
      `uvm_fatal("MONITOR", "Virtual interface not found")
  endfunction

  task run_phase(uvm_phase phase);
    `uvm_info("MONITOR", "data_monitor.run_phase start", UVM_LOW)
    forever begin
      @(posedge vif.clk);

      if (vif.rst_n) begin
        `uvm_info("MONITOR", $sformatf("data_in=%02b data_out=%02b", vif.data_in, vif.data_out), UVM_LOW)
      end

    end
  endtask

endclass // data_monitor

//----------------------------------------
// UVM AGENT
//----------------------------------------
class data_agent extends uvm_agent;
  `uvm_component_utils(data_agent)

  data_sequencer sequencer;
  data_driver    driver;
  data_monitor   monitor;

  function new(string name = "data_agent", uvm_component parent = null);
    super.new(name, parent);
  endfunction

  function void build_phase(uvm_phase phase);
    super.build_phase(phase);
    `uvm_info("AGENT", "data_agent.build_phase start", UVM_LOW)

    sequencer = data_sequencer::type_id::create( "sequencer", this );
    driver    = data_driver   ::type_id::create( "driver"   , this );
    monitor   = data_monitor  ::type_id::create( "monitor"  , this );
  endfunction

  function void connect_phase(uvm_phase phase);
    super.connect_phase(phase);
    `uvm_info("AGENT", "data_agent.connect_phase start", UVM_LOW)

    // SequencerとDriverの間にデータを受け渡すための接続を作っている処理
    // UVMでは、Sequencerが生成・管理するトランザクションをDriverが受け取ってDUTに入力する
    driver.seq_item_port.connect( sequencer.seq_item_export );
    `uvm_info("AGENT", "data_agent.connect_phase connected driver-sequencer", UVM_LOW)
  endfunction

endclass // data_agent

//----------------------------------------
// UVM ENV
//----------------------------------------
class data_env extends uvm_env;
  `uvm_component_utils(data_env)

  data_agent agent;

  function new(string name="data_env", uvm_component parent=null);
    super.new(name, parent);
  endfunction

  function void build_phase(uvm_phase phase);
    super.build_phase(phase);
    `uvm_info("ENV", "data_env.build_phase start", UVM_LOW)
    agent = data_agent::type_id::create("agent", this);
  endfunction
endclass

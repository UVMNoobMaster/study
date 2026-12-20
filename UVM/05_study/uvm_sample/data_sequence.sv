//----------------------------------------
// UVM SEQUENCE
//----------------------------------------
class data_sequence extends uvm_sequence #(data_item);
  `uvm_object_utils(data_sequence)

  function new(string name = "data_sequence");
    super.new(name);
  endfunction

  task body();
    data_item item;

    // begin~endを100回繰り返す
    //  repeat (100) begin
    // forループに書き換え
    for(int i=0; i<100; i++) begin
      item = data_item::type_id::create("item");
      start_item(item);

      // ランダム値の生成に失敗したかどうかを判定
      if( item.randomize()==0 ) begin
        `uvm_fatal("SEQ", "Randomize failed")
      end

      // forループ最後でlastを有効化
      item.last = (i==99);

      `uvm_info("SEQ", $sformatf("data_in=%02b", item.data_in), UVM_LOW)
      finish_item(item);
    end
  endtask
endclass

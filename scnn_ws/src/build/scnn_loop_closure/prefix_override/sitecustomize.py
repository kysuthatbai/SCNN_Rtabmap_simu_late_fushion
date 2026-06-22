import sys
if sys.prefix == '/usr':
    sys.real_prefix = sys.prefix
    sys.prefix = sys.exec_prefix = '/home/sonvu/scnn_ws/src/install/scnn_loop_closure'

# Phase 2：稳定性与隔离进展

## 真实模型隔离

使用 SHA-256 `1be71ec1a9164128aeefac5418209b62046411b837b84f650d357a4bbf9f798a` 的 `/tmp/neurx-server-phase2-final/neurx_serve`，运行 `python3 -u tests/inference_server/phase2_isolation.py`，返回 0。Alice 与 Bob 分别发送中文记名请求并交替提问，返回 `Alice` 和 `Bob`；同一客户端的十次追加历史请求输出 0 至 9；清空客户端历史后新会话返回 Carol；流式连接收到头后断开，随后请求返回 `2 + 2 equals **4**.`。以上为单次 PASS，完整日志见 `inference_server_v1_phase2_isolation.log`。这是无状态 API，客户端清空消息历史不等同于服务端 `/reset` 端点，当前没有该端点，因此服务端 `/reset` 为 NOT TESTED / 不存在。并未测量断连后 GPU 到停止的准确时间，也未验证排队时断连取消。

## 错误探针（首次运行）

`python3 -u tests/inference_server/phase2_errors.py` 对上述二进制使用不存在的模型路径，不加载 GPU。非法 JSON、缺失或空 messages、错误 model、非法 temperature、top_k 均返回 400。负数 max_tokens 和未知参数返回 503，测试退出 1：前者在加载模型之后才检查，后者没有白名单检查。完整输出 `/tmp/neurx-phase2-errors.log`。随后调整源码，以 `/tmp/neurx-server-phase2-r2/build.sh` 隔离编译，SHA-256 `1a0587d6b192f15567d013cdbefeea7ae289769a04619a093c859b009290a156`。命令 `NEURX_SERVER_BINARY=/tmp/neurx-server-phase2-r2/neurx_serve python3 -u tests/inference_server/phase2_errors.py` 返回 0，八项均为 JSON 400，输出 `/tmp/neurx-phase2-errors-r2.log`。因此这八项为 PASS，超长 prompt、排队超时和模型推理异常仍 NOT TESTED。

## 长时稳定性

`tests/inference_server/phase2_stability.py` 已准备，默认 100 次顺序、10 客户端并发和 1800 秒持续运行，尚未执行。内存、排队、P50/P95、错误与持续资源趋势均 NOT TESTED。

mkdir -p /tmp/neurx-runtime-safety-races-asan
cc -O1 -fsanitize=address -fno-omit-frame-pointer -std=c11 -D_POSIX_C_SOURCE=200809L -Wall -Wextra -Werror -c \
	src/serving/native/serving_socket.c \
	-o /tmp/neurx-runtime-safety-races-asan/serving_socket.o
/usr/bin/nvcc -I /app/shuwen/neurx/src/serving/native -O1 -Xcompiler=-fsanitize=address,-fno-omit-frame-pointer -std=c++17 -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0 --fmad=false \
	reports/v1_acceptance_20261218_runtime_safety/registry_races.cpp \
	src/runtime/model/json.cpp src/runtime/model/bpe_tokenizer.cpp \
	src/runtime/model/qwen35_native_image.cpp \
	backend/platform/cuda/qwen35_model_session.cu backend/platform/cuda/qwen35_real_layer.cu backend/platform/cuda/hybrid_complete_stack.cu backend/platform/cuda/hybrid_complete_layer.cu backend/platform/cuda/hybrid_moe_layer.cu backend/platform/cuda/hybrid_decoder_layer.cu backend/platform/cuda/hybrid_attention_cuda.cu backend/platform/cuda/hybrid_deltanet_cuda.cu backend/platform/cuda/hybrid_deltanet_bf16.cu backend/platform/cuda/hybrid_moe_bf16.cu src/runtime/model/hybrid_config.cpp src/runtime/model/mapped_weight_store.cpp src/runtime/model/architecture_registry.cpp src/runtime/model/qwen35_checkpoint_binding.cpp src/runtime/model/qwen35_weight_reader.cpp src/runtime/model/qwen35_image_positions.cpp backend/platform/cuda/qwen35_vision_encoder.cu backend/platform/cuda/qwen35_vision_position.cpp backend/platform/cuda/qwen35_vision_block.cu backend/platform/cuda/qwen35_vision_attention.cu backend/platform/cuda/qwen35_vision_merger.cu backend/platform/cuda/qwen35_vision_norm.cu backend/platform/cuda/qwen35_vision_mlp.cu backend/platform/cuda/qwen35_vision_patch.cu src/runtime/model/qwen35_vision_binding.cpp \
	/tmp/neurx-runtime-safety-races-asan/serving_socket.o \
	-lcublas -lcrypto -licui18n -licuuc -licudata -lpng -ljpeg \
	-o /tmp/neurx-runtime-safety-races-asan/neurx_serve
g++ -O1 -fsanitize=address -fno-omit-frame-pointer -std=c++17 -Wall -Wextra -Werror \
	test/openai_gateway_fake_backend.cpp \
	/tmp/neurx-runtime-safety-races-asan/serving_socket.o \
	-o /tmp/neurx-runtime-safety-races-asan/openai_gateway_fake_backend

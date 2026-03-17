DATA_DIR ?= data
OUTPUT_DIR ?= output

URL_11B   = "https://cloud.tsinghua.edu.cn/d/e47e6d0d828e464d89d6/files/?p=%2F200354914_JL1PT02A03_20250303005526_tiange.dat&dl=1"
URL_10B_1 = "https://cloud.tsinghua.edu.cn/d/fbe6a5715d344a05a120/files/?p=%2F10B%2FCATCH_0B_EVT_1131_081_20260226T140000_1AA.dat&dl=1"
URL_10B_2 = "https://cloud.tsinghua.edu.cn/d/fbe6a5715d344a05a120/files/?p=%2F10B%2FCATCH_0B_EVT_1131_083_20260226T110000_1BA.dat&dl=1"

DATA_11B   = $(DATA_DIR)/200354914_JL1PT02A03_20250303005526_tiange.dat
DATA_10B_1 = $(DATA_DIR)/CATCH_0B_EVT_1131_081_20260226T140000_1AA.dat
DATA_10B_2 = $(DATA_DIR)/CATCH_0B_EVT_1131_083_20260226T110000_1BA.dat

$(DATA_DIR):
	mkdir -p $(DATA_DIR)

# 下载数据
$(DATA_11B): | $(DATA_DIR)
	curl -L $(URL_11B) -o $@

$(DATA_10B_1): | $(DATA_DIR)
	curl -L $(URL_10B_1) -o $@

$(DATA_10B_2): | $(DATA_DIR)
	curl -L $(URL_10B_2) -o $@

.PHONY: download-data
download-data: $(DATA_11B) $(DATA_10B_1) $(DATA_10B_2)

# 删除 output
.PHONY: clean
clean:
	rm -rf $(OUTPUT_DIR)

# 测试
.PHONY: test-11B test-10B-1 test-10B-2

test-11B: $(DATA_11B)
	python pipeline_new.py \
		--input "$(DATA_DIR)/200354914_JL1PT02A03_20250303005526_tiange.dat" \
		--output $(OUTPUT_DIR) \
		--detector "11B"

test-10B-1: $(DATA_10B_1)
	python pipeline_new.py \
		--input "$(DATA_DIR)/CATCH_0B_EVT_1131_081_20260226T140000_1AA.dat" \
		--output $(OUTPUT_DIR) \
		--detector "10B" \
		--data "sci"

test-10B-2: $(DATA_10B_2)
	python pipeline_new.py \
		--input "$(DATA_DIR)/CATCH_0B_EVT_1131_083_20260226T110000_1BA.dat" \
		--output $(OUTPUT_DIR) \
		--detector "10B" \
		--data "hk"

# 删除 output 后重新测试
.PHONY: retest-11B retest-10B-1 retest-10B-2

retest-11B: clean test-11B
retest-10B-1: clean test-10B-1
retest-10B-2: clean test-10B-2

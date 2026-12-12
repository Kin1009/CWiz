WIZC ?= /Volumes/Code/Wiz/build/wizc
STOCK_MODEL := /Volumes/Code/Wiz/emulator/models/fx-580VN X
BUILD := build
ROM := $(BUILD)/algorithm.bin
MODEL := $(BUILD)/model
EVIDENCE := $(BUILD)/evidence
SRC := main.cwiz algo_mem.cwiz algo_program.cwiz algo_turtle.cwiz algo_ui.cwiz

.PHONY: build model pretest run clean

build: $(ROM)

$(ROM): $(SRC)
	mkdir -p $(BUILD)
	$(WIZC) --cwapp -o $(ROM) main.cwiz

model: $(ROM)
	python3 tools/make_model.py --rom $(ROM) --stock "$(STOCK_MODEL)" --out $(MODEL)

pretest: build model
	python3 tools/drive_algoapp.py --rom $(ROM) --model $(MODEL) --out $(EVIDENCE)

run: model
	open -a CasioEmuMsvc --args --model $(MODEL)

clean:
	rm -rf $(BUILD)

# Run the Ubuntu NAS playbook. LOCAL=1 runs on this machine instead of over SSH;
# ARGS passes extra ansible-playbook options, e.g. make apply ARGS="--tags samba"
VENV := .venv
BIN := $(abspath $(VENV))/bin
VAULT := ansible/group_vars/nas/vault.yml
LOCAL_ARGS := $(if $(LOCAL),--connection local -e ansible_python_interpreter=/usr/bin/python3)
VAULT_ARGS := $(if $(wildcard $(VAULT)),$(if $(ANSIBLE_VAULT_PASSWORD_FILE),,--ask-vault-pass))
PLAYBOOK = cd ansible && $(BIN)/ansible-playbook --ask-become-pass $(LOCAL_ARGS) $(VAULT_ARGS)

.PHONY: setup vault plan apply create-pool lint

setup:
	python3 -m venv $(VENV)
	$(BIN)/pip install --quiet --upgrade pip
	$(BIN)/pip install --quiet -r requirements.txt
	cd ansible && $(BIN)/ansible-galaxy collection install -r requirements.yml -p collections
	test -f ansible/inventory.yml || cp ansible/inventory.example.yml ansible/inventory.yml

# Never leave a plaintext vault behind if encryption fails
vault:
	@if [ ! -f $(VAULT) ]; then \
	  install -D -m 600 ansible/vault.example.yml $(VAULT) && \
	  $(BIN)/ansible-vault encrypt $(VAULT) || { rm -f $(VAULT); exit 1; }; \
	fi
	$(BIN)/ansible-vault edit $(VAULT)

plan:
	$(PLAYBOOK) site.yml --check --diff $(ARGS)

apply:
	$(PLAYBOOK) site.yml $(ARGS)

create-pool:
	$(PLAYBOOK) create-pool.yml $(ARGS)

lint:
	$(BIN)/yamllint --strict .
	PATH=$(BIN):$$PATH ansible-lint

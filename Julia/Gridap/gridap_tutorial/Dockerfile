# Julia + JupyterLab + Gridap + GridapGmsh + Gmsh.jl
FROM julia:1.11-bookworm

# System deps for JupyterLab
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3-venv git ca-certificates tini \
 && rm -rf /var/lib/apt/lists/*

# Install JupyterLab in its own Python environment
RUN python3 -m venv /opt/jupyter \
 && /opt/jupyter/bin/pip install --no-cache-dir jupyterlab
ENV PATH="/opt/jupyter/bin:${PATH}"

# Let IJulia use this Jupyter
ENV JUPYTER=/opt/jupyter/bin/jupyter

# Preinstall Julia packages
RUN JULIA_NUM_PRECOMPILE_TASKS=2 julia -e 'using Pkg; Pkg.add(["IJulia","Gridap","GridapGmsh","Gmsh"]); Pkg.precompile()'

WORKDIR /work
EXPOSE 8888

# Start JupyterLab bound to all interfaces 
# Disable token/password, local use only.
ENTRYPOINT ["/usr/bin/tini","--"]
CMD ["jupyter","lab","--ip=0.0.0.0","--no-browser","--allow-root","--IdentityProvider.token=","--notebook-dir=/work"]

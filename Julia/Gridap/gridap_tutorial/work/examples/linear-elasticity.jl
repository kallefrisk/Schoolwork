# Exported from linear-elasticity.ipynb. See the notebook for explanations.

# Finite element approximation
using Gridap
using GridapGmsh
using LinearAlgebra: tr

mesh_file = joinpath(@__DIR__, "..", "meshes", "square_0.05.msh")
model = GmshDiscreteModel(mesh_file)
reffe = ReferenceFE(lagrangian, VectorValue{2,Float64}, 1)
V0 = TestFESpace(model, reffe; conformity=:H1, dirichlet_tags="boundary")
g(x) = VectorValue(0.01*x[1], 0.02*x[2])
U = TrialFESpace(V0, g)
Ω = Triangulation(model)
dΩ = Measure(Ω, 2);


λ = 1.0
μ = 1.0
ε = symmetric_gradient
σ(E) = 2*μ*E + λ*tr(E)*one(E)
f(x) = VectorValue(0.0, 0.0)

a(u, v) = ∫(ε(v) ⊙ (σ ∘ ε(u))) * dΩ
L(v) = ∫(v ⋅ f) * dΩ
op = AffineFEOperator(a, L, U, V0)
uh = solve(op);


e = uh - g
el2 = sqrt(sum(∫(e ⋅ e) * dΩ))
println("L2 error: ", el2)

output_dir = joinpath(@__DIR__, "results")
mkpath(output_dir)
writevtk(Ω, joinpath(output_dir, "elasticity"), cellfields=["uh" => uh]);



# Exported from heat-equation.ipynb. See the notebook for explanations.

using Gridap
using GridapGmsh

mesh_file = joinpath(@__DIR__, "..", "meshes", "square_0.05.msh")
model = GmshDiscreteModel(mesh_file)
reffe = ReferenceFE(lagrangian, Float64, 1)
V0 = TestFESpace(model, reffe; conformity=:H1, dirichlet_tags="boundary")
U = TrialFESpace(V0, 0.0)
Ω = Triangulation(model)
dΩ = Measure(Ω, 6);


# Backward Euler
T = 0.1
N = 20
k = T / N
u_exact(t, x) = exp(-2 * π^2 * t) * sin(π*x[1]) * sin(π*x[2])
u0(x) = u_exact(0.0, x)

a(u, v) = ∫(u*v + k*(∇(u) ⋅ ∇(v))) * dΩ
A = assemble_matrix(a, U, V0);


uh = interpolate(u0, U)
for n in 1:N
    L(v) = ∫(uh * v) * dΩ
    b = assemble_vector(L, V0)
    global uh = FEFunction(U, A \ b)
end


# The solution at the final time
uT(x) = u_exact(T, x)
e = uh - uT
el2 = sqrt(sum(∫(e * e) * dΩ))
println("L2 error at T = $T: ", el2)

output_dir = joinpath(@__DIR__, "results")
mkpath(output_dir)
writevtk(Ω, joinpath(output_dir, "heat"), cellfields=["uh" => uh]);



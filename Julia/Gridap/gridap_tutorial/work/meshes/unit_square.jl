using GridapGmsh
using GridapGmsh: gmsh
using Gridap.Geometry: get_node_coordinates, get_cell_node_ids
using LinearAlgebra: norm

target_size = 0.05
gmsh.initialize()
gmsh.model.add("unit_square")
gmsh.model.geo.addPoint(0.0, 0.0, 0.0, target_size, 1) # last argument is optional identifier, unique per dimension
gmsh.model.geo.addPoint(1.0, 0.0, 0.0, target_size, 2)
gmsh.model.geo.addPoint(1.0, 1.0, 0.0, target_size, 3)
gmsh.model.geo.addPoint(0.0, 1.0, 0.0, target_size, 4)

gmsh.model.geo.addLine(1, 2, 1) 
gmsh.model.geo.addLine(2, 3, 2) # line 2 goes from point 2 to point 3
gmsh.model.geo.addLine(3, 4, 3)
gmsh.model.geo.addLine(4, 1, 4)

gmsh.model.geo.addCurveLoop([1, 2, 3, 4], 1)

gmsh.model.geo.addPlaneSurface([1], 1)

gmsh.model.geo.synchronize()

# Define physical groups without the string argument
edges_tag = gmsh.model.addPhysicalGroup(1, [1, 2, 3, 4])   # edges
corners_tag = gmsh.model.addPhysicalGroup(0, [1, 2, 3, 4]) # corners
domain_tag = gmsh.model.addPhysicalGroup(2, [1])           # surface

# Set names for the physical groups
gmsh.model.setPhysicalName(1, edges_tag, "boundary")
gmsh.model.setPhysicalName(0, corners_tag, "boundary")
gmsh.model.setPhysicalName(2, domain_tag, "domain")

for (name, edge, corners) in [
    ("bottom", 1, [1, 2]),
    ("right", 2, [2, 3]),
    ("top", 3, [3, 4]),
    ("left", 4, [4, 1])
]
    edge_tag = gmsh.model.addPhysicalGroup(1, [edge])
    corner_tag = gmsh.model.addPhysicalGroup(0, corners)
    gmsh.model.setPhysicalName(1, edge_tag, name)
    gmsh.model.setPhysicalName(0, corner_tag, name)
end

gmsh.model.mesh.generate(2)
gmsh.option.setNumber("Mesh.MshFileVersion", 2.2)
mesh_file = joinpath(@__DIR__, "square_$(target_size).msh")
gmsh.write(mesh_file)
gmsh.finalize()

model = GmshDiscreteModel(mesh_file)
points = get_node_coordinates(model)
triangles = get_cell_node_ids(model)
h = maximum(norm(points[i] - points[j])
            for triangle in triangles for i in triangle for j in triangle)
println("Maximal triangle diameter: ", h)

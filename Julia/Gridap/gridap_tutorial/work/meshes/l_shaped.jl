using GridapGmsh: gmsh

target_size = 0.1
corner_size = 0.1  # Reduce this to request smaller elements near the inner corner.
gmsh.initialize()
gmsh.model.add("l_shaped")

points = [(0, 0), (1, 0), (1, 0.5), (0.5, 0.5), (0.5, 1), (0, 1)]
for (i, (x, y)) in enumerate(points)
    point_size = i == 4 ? corner_size : target_size
    gmsh.model.geo.addPoint(x, y, 0, point_size, i)
end

edges = [(1, 2), (2, 3), (3, 4), (4, 5), (5, 6), (6, 1)]
for (i, (p, q)) in enumerate(edges)
    gmsh.model.geo.addLine(p, q, i)
end
gmsh.model.geo.addCurveLoop([1, 2, 3, 4, 5, 6], 1)
gmsh.model.geo.addPlaneSurface([1], 1)
gmsh.model.geo.synchronize()

edge_names = ["bottom", "right", "inner_horizontal", "inner_vertical", "top", "left"]
for (i, (p, q)) in enumerate(edges)
    edge_tag = gmsh.model.addPhysicalGroup(1, [i])
    point_tag = gmsh.model.addPhysicalGroup(0, [p, q])
    gmsh.model.setPhysicalName(1, edge_tag, edge_names[i])
    gmsh.model.setPhysicalName(0, point_tag, edge_names[i])
end
for dim in (0, 1)
    tag = gmsh.model.addPhysicalGroup(dim, [1, 2, 3, 4, 5, 6])
    gmsh.model.setPhysicalName(dim, tag, "boundary")
end
tag = gmsh.model.addPhysicalGroup(2, [1])
gmsh.model.setPhysicalName(2, tag, "domain")

gmsh.model.mesh.generate(2)
gmsh.option.setNumber("Mesh.MshFileVersion", 2.2)
gmsh.write(joinpath(@__DIR__, "l_shaped.msh"))
gmsh.finalize()

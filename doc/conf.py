"""Configure the Sphinx build for the project guide and Python API."""

from importlib.metadata import version as package_version

project = "Dot Agents Directory"
release = package_version("dot-agents-directory")
extensions = ["myst_parser", "sphinx.ext.autodoc", "sphinx.ext.napoleon"]

myst_heading_anchors = 3

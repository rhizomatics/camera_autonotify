# RFC0009 - Pipelines

| Raised | Status | Closed | Implementation |
|---|---|---|---|
|  | Idea |  |  |

## Summary

The OpenALPR integration is supported at present as a way of detecting and extracting licence info from an image.

This is one of several image processing options in Home Assistant, and a framework that can be extended further.

Allow a pipeline to be defined that links 1 or more of these image processors, using conditions to optionally control next steps ( or reuse a Home Assistant sequence type helper ). Any camera/zone or selected object type in a zone/camera can have one of these pipelines attached, so it executes on every image.

## Issues

- Lack of Image Processing integrations
- Unexpected event generations by image processors
- Limited inputs, must be an entity or similar
- Structure of HA Image Processing is poor fit - they are setup more as daemons than oracles, of which the input limitations and event generation is one aspect

package io.lumina.agent.api.controller;

import io.lumina.agent.api.dto.ToolCatalogConfigDTO;
import io.lumina.agent.service.ToolCatalogService;
import io.lumina.common.annotation.RequirePermission;
import io.lumina.common.core.R;
import io.lumina.framework.audit.annotation.Audit;
import jakarta.validation.Valid;
import jakarta.validation.constraints.Pattern;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.validation.annotation.Validated;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

@Slf4j
@Validated
@RestController
@RequiredArgsConstructor
@RequirePermission("monitor")
@RequestMapping("/api/v1/tools/catalog")
public class ToolCatalogController {
    private final ToolCatalogService service;

    @GetMapping
    public R<List<ToolCatalogService.ToolConfig>> list() {
        return R.success(service.listGlobal());
    }

    @PutMapping("/{name}")
    @RequirePermission("monitor")
    @Audit(module = "tool", action = "UPDATE", targetIdParam = "name")
    public R<Void> save(@PathVariable("name") @Pattern(regexp = "[a-zA-Z0-9_-]{1,64}") String name,
                        @Valid @RequestBody ToolCatalogConfigDTO request) {
        service.saveGlobal(name, request);
        return R.success();
    }
}

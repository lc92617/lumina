package io.lumina.agent.api.controller;

import io.lumina.agent.infrastructure.config.AgentWebSecurityConfig;
import io.lumina.agent.api.dto.SkillDTO;
import io.lumina.agent.service.LongTermMemoryService;
import io.lumina.agent.service.SkillService;
import io.lumina.common.core.BaseContext;
import io.lumina.common.core.LoginContext;
import io.lumina.common.util.JwtUtil;
import io.lumina.framework.cache.RedisCacheManager;
import io.lumina.framework.exception.GlobalExceptionHandler;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.test.util.ReflectionTestUtils;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.web.servlet.HandlerInterceptor;
import org.springframework.web.servlet.config.annotation.InterceptorRegistry;

import java.util.List;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;

@ExtendWith(MockitoExtension.class)
class AgentWebSecurityTest {

    private static final String PATH = "/api/v1/long-term-memories";
    private static final String SKILLS_PATH = "/api/v1/skills";

    @Mock
    private LongTermMemoryService memoryService;

    @Mock
    private SkillService skillService;

    @Mock
    private RedisCacheManager redisCacheManager;

    private MockMvc mvc;
    private String token;

    @BeforeEach
    void setUp() {
        JwtUtil jwtUtil = new JwtUtil();
        ReflectionTestUtils.setField(jwtUtil, "secretKey", "long-term-memory-test-key-at-least-32-bytes");
        token = jwtUtil.generateToken("alice",
                Map.of("userId", 42, "tenantId", 7, "permissions", "skill:list,skill:create"), 60_000L);
        var config = new AgentWebSecurityConfig(jwtUtil, redisCacheManager);
        var registry = new InterceptorRegistry() {
            List<HandlerInterceptor> registeredInterceptors() {
                return getInterceptors().stream().map(HandlerInterceptor.class::cast).toList();
            }
        };
        config.addInterceptors(registry);
        mvc = MockMvcBuilders.standaloneSetup(new LongTermMemoryController(memoryService), new SkillController(skillService))
                .setControllerAdvice(new GlobalExceptionHandler())
                .addInterceptors(registry.registeredInterceptors().toArray(HandlerInterceptor[]::new))
                .build();
    }

    @AfterEach
    void clearContext() {
        BaseContext.clear();
    }

    @Test
    void usesVerifiedUserAndTenantThenClearsContext() throws Exception {
        when(memoryService.list(42L, null, 100)).thenAnswer(invocation -> {
            assertThat(BaseContext.getTenantId()).isEqualTo(7L);
            return List.of();
        });

        mvc.perform(get(PATH).header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
                        .header("X-User-Id", "99").header("X-Tenant-Id", "88"))
                .andExpect(jsonPath("$.code").value(200));
        mvc.perform(delete(PATH + "/12").header(HttpHeaders.AUTHORIZATION, "Bearer " + token))
                .andExpect(jsonPath("$.code").value(200));

        verify(memoryService).delete(42L, 12L);
        assertThat(BaseContext.current()).isNull();
    }

    @Test
    void rejectsRequestsWithOnlyIdentityHeadersOrWithARevokedToken() throws Exception {
        mvc.perform(get(PATH).header("X-User-Id", "42").header("X-Tenant-Id", "7"))
                .andExpect(jsonPath("$.code").value(401));

        when(redisCacheManager.isTokenBlacklisted(token)).thenReturn(true);
        mvc.perform(delete(PATH).header(HttpHeaders.AUTHORIZATION, "Bearer " + token))
                .andExpect(jsonPath("$.code").value(401));

        verifyNoInteractions(memoryService);
        assertThat(BaseContext.current()).isNull();
    }

    @Test
    void appliesSkillClassAndMethodPermissionsUsingCurrentPermissionSnapshot() throws Exception {
        when(redisCacheManager.getPermissionSnapshot(42L)).thenReturn("skill:list", "skill:list", "skill:create");
        when(skillService.list(null, 1, 20)).thenAnswer(invocation -> {
            assertThat(BaseContext.getTenantId()).isEqualTo(7L);
            return List.of();
        });
        when(skillService.create(any(SkillDTO.class))).thenAnswer(invocation -> {
            assertThat(BaseContext.getUserId()).isEqualTo(42L);
            assertThat(BaseContext.getTenantId()).isEqualTo(7L);
            return null;
        });

        mvc.perform(get(SKILLS_PATH).header(HttpHeaders.AUTHORIZATION, "Bearer " + token))
                .andExpect(jsonPath("$.code").value(200));

        String body = """
                {"name":"example","description":"example description","content":"example content"}
                """;
        mvc.perform(post(SKILLS_PATH).header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
                        .header("X-Permissions", "skill:create").contentType(MediaType.APPLICATION_JSON).content(body))
                .andExpect(jsonPath("$.code").value(403));
        assertThat(BaseContext.current()).isNull();

        mvc.perform(post(SKILLS_PATH).header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
                        .contentType(MediaType.APPLICATION_JSON).content(body))
                .andExpect(jsonPath("$.code").value(200));
        verify(skillService).create(any(SkillDTO.class));
        assertThat(BaseContext.current()).isNull();
    }

    @Test
    void reusesAuthenticatedStandaloneContextAndStillEnforcesPermissions() throws Exception {
        BaseContext.setCurrent(new LoginContext(7L, 42L, "alice", null, new String[]{"skill:list"}));
        mvc.perform(get(SKILLS_PATH)).andExpect(jsonPath("$.code").value(200));
        verify(skillService).list(null, 1, 20);
        assertThat(BaseContext.current()).isNull();

        BaseContext.setCurrent(new LoginContext(7L, 42L, "alice", null, new String[0]));
        mvc.perform(get(SKILLS_PATH)).andExpect(jsonPath("$.code").value(403));
        verifyNoInteractions(redisCacheManager);
        assertThat(BaseContext.current()).isNull();
    }
}

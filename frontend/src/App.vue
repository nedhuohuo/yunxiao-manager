<template>
  <el-container class="layout">
    <el-aside width="210px" class="aside">
      <div class="logo">云效管理工具</div>
      <el-menu :default-active="route.path" router>
        <el-menu-item index="/workitems"><el-icon><List /></el-icon>任务/缺陷</el-menu-item>
        <el-menu-item index="/batch"><el-icon><Plus /></el-icon>批量创建</el-menu-item>
        <el-menu-item index="/templates"><el-icon><Files /></el-icon>模板管理</el-menu-item>
        <el-menu-item index="/push-rules"><el-icon><Bell /></el-icon>推送规则</el-menu-item>
        <el-menu-item index="/logs"><el-icon><Tickets /></el-icon>执行日志</el-menu-item>
        <el-menu-item index="/settings"><el-icon><Setting /></el-icon>设置</el-menu-item>
      </el-menu>
    </el-aside>
    <el-container>
      <el-header class="header">{{ route.meta.title || '云效管理工具' }}</el-header>
      <el-main><router-view /></el-main>
    </el-container>
  </el-container>
</template>

<script setup lang="ts">
import { useRoute } from 'vue-router'
const route = useRoute()
</script>

<style>
html, body, #app { height: 100%; margin: 0; }
.layout { height: 100vh; }
.aside { background: #001529; }
.logo { color: #fff; font-size: 16px; font-weight: 600; padding: 18px 16px; }
.aside .el-menu { background: transparent; border-right: none; }
.aside .el-menu-item { color: #c9d1d9; }
.aside .el-menu-item.is-active { color: #fff; background: #1677ff; }
.header { display: flex; align-items: center; font-size: 18px; font-weight: 600; background: #fff; border-bottom: 1px solid #eee; }
.el-main { background: #f5f7fa; }
</style>

<script setup lang="ts">
/**
 * 单个模型服务的字段区：协议、供应商、API 版本、地址、模型、维度与密钥。
 *
 * Embedding 与 LLM 步骤共用；字段对象由父组件持有并直接更新，协议切换
 * 通过事件交回父组件处理（默认 Base URL 替换与校验清理）。
 */

import type { ModelProtocol } from '@/api/connectivity'
import BaseSelect from '@/components/BaseSelect.vue'
import type { ModelServiceKey } from '@/composables/useSettings'
import FormField from '@/components/FormField.vue'
import type { ModelServiceFormModel } from '@/features/settings/formTypes'
import { protocolOption, protocolOptionsFor } from '@/features/settings/protocols'

const props = defineProps<{
  /** 当前服务：用于生成字段 id、错误键与按服务过滤协议 */
  service: ModelServiceKey
  /** 父组件持有的可编辑字段对象 */
  model: ModelServiceFormModel
  /** 当前字段错误集合，键为 `${service}-${field}` */
  errors: Record<string, string>
  /** 已保存配置是否包含密钥 */
  apiKeyConfigured: boolean
}>()

const apiKey = defineModel<string>('apiKey', { required: true })

const emit = defineEmits<{ 'protocol-change': [] }>()

/** 生成字段 id 与错误键 */
function fieldId(field: string): string {
  return `${props.service}-${field}`
}

/** 更新协议字段；选择值在协议枚举范围内 */
function handleProtocolValue(value: string) {
  props.model.protocol = value as ModelProtocol
}
</script>

<template>
  <div class="mt-4 grid gap-4 sm:grid-cols-2">
    <FormField
      label="协议"
      :for-id="fieldId('protocol')"
      :error="errors[fieldId('protocol')]"
      hint="协议决定实际请求方式；请按服务商文档选择，并确认 Base URL 与协议匹配。"
      v-slot="{ invalid, described }"
    >
      <BaseSelect
        :id="fieldId('protocol')"
        :model-value="model.protocol"
        :options="protocolOptionsFor(service)"
        :invalid="invalid"
        :described-by="described"
        @update:model-value="handleProtocolValue"
        @change="emit('protocol-change')"
      />
    </FormField>

    <FormField
      label="供应商标识（可选）"
      :for-id="fieldId('provider')"
      :error="errors[fieldId('provider')]"
      hint="仅用于标识，不参与调用；留空时使用协议名称。"
      v-slot="{ invalid, described }"
    >
      <input
        :id="fieldId('provider')"
        v-model="model.provider"
        type="text"
        placeholder="留空使用协议名称"
        class="input"
        :aria-invalid="invalid"
        :aria-describedby="described"
      />
    </FormField>

    <FormField
      v-if="protocolOption(model.protocol).requiresApiVersion"
      label="API 版本"
      :for-id="fieldId('api-version')"
      :error="errors[fieldId('api-version')]"
      hint="Azure 部署要求的 api-version，例如 2024-10-21。"
      v-slot="{ invalid, described }"
    >
      <input
        :id="fieldId('api-version')"
        v-model="model.api_version"
        type="text"
        placeholder="2024-10-21"
        class="input"
        :aria-invalid="invalid"
        :aria-describedby="described"
      />
    </FormField>

    <FormField
      label="Base URL"
      :for-id="fieldId('base-url')"
      :error="errors[fieldId('base-url')]"
      hint="模型服务的接口地址；请按协议选择匹配的地址，并填写服务商 API 文档中的值。"
      class="sm:col-span-2"
      v-slot="{ invalid, described }"
    >
      <input
        :id="fieldId('base-url')"
        v-model="model.base_url"
        type="url"
        :placeholder="protocolOption(model.protocol).placeholder"
        class="input"
        :aria-invalid="invalid"
        :aria-describedby="described"
      />
    </FormField>

    <FormField
      :label="model.protocol === 'azure_openai' ? '部署名称' : '模型名称'"
      :for-id="fieldId('model')"
      :error="errors[fieldId('model')]"
      :hint="
        model.protocol === 'azure_openai'
          ? 'Azure OpenAI 中模型名称指部署名称，例如 my-deployment。'
          : '要调用的模型；名称错误或账号无权访问会导致调用失败。'
      "
      v-slot="{ invalid, described }"
    >
      <input
        :id="fieldId('model')"
        v-model="model.model"
        type="text"
        :placeholder="service === 'embedding' ? 'text-embedding-3-small' : 'gpt-4.1-mini'"
        class="input"
        :aria-invalid="invalid"
        :aria-describedby="described"
      />
    </FormField>

    <FormField
      v-if="service === 'embedding'"
      label="向量维度"
      :for-id="fieldId('dimension')"
      :error="errors[fieldId('dimension')]"
      hint="模型输出向量的长度，必须与模型真实维度一致；填错会导致检索结果异常。"
      v-slot="{ invalid, described }"
    >
      <input
        :id="fieldId('dimension')"
        v-model.number="model.dimension"
        type="number"
        min="1"
        max="65536"
        class="input"
        :aria-invalid="invalid"
        :aria-describedby="described"
      />
    </FormField>

    <FormField
      label="API Key"
      :for-id="fieldId('api-key')"
      :error="errors[fieldId('api-key')]"
      :hint="
        apiKeyConfigured
          ? '已配置；留空保持原密钥'
          : '在服务商控制台创建；只保存在本机，不会回显。'
      "
      class="sm:col-span-2"
      v-slot="{ invalid, described }"
    >
      <input
        :id="fieldId('api-key')"
        v-model="apiKey"
        type="password"
        autocomplete="new-password"
        :placeholder="apiKeyConfigured ? '已配置，留空保持不变' : '请输入 API Key'"
        class="input"
        :aria-invalid="invalid"
        :aria-describedby="described"
      />
    </FormField>
  </div>
</template>
